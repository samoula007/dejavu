// Writes the public table of all candidate pairs (../data/public/dejavu_pairs.csv) from the private freeze,
// with the same neutral category names and the same filtered notes as the website.
// Run: FREEZE_DIR=/path/to/private/freeze node --no-warnings scripts/public-data.ts
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { line } from "../lib/csv.ts";
import { plainVerbs, toEntry, withNames } from "../lib/freeze.ts";
import { parseCsvRows } from "../lib/parse.ts";
import { PART } from "../lib/parts.ts";

const dir = resolve(process.env.FREEZE_DIR ?? "../data/freeze_2026-12-25"), file = join(dir, "DejaVu_Final.csv");
if (!existsSync(file)) { console.error(`No DejaVu_Final.csv in ${dir}. Set FREEZE_DIR to the private freeze.`); process.exit(1); }
const src = readFileSync(file), sha = createHash("sha256").update(src).digest("hex");
const wanted = /^([0-9a-f]{64}) +DejaVu_Final\.csv$/m.exec(readFileSync(join(dir, "SHA256SUMS"), "utf8"))?.[1];
if (sha !== wanted) { console.error("DejaVu_Final.csv differs from its checksum in SHA256SUMS."); process.exit(1); }

const [head, ...rows] = parseCsvRows(src.toString("utf8").replace(/^\uFEFF/, "")), names = head!.cells;
const BY = { human: "human", astra: "GPT-6.3 Astra", both: "human and GPT-6.3 Astra" } as const;
const PDF: Record<string, string> = { "Located in both PDFs": "found in both PDFs", "Missing from one or both PDFs": "missing from one or both PDFs", "Correction published": "correction published" };
const HEAD = ["pair", "case", "article_a", "figure_a", "title_a", "article_b", "figure_b", "title_b", "category", "category_name", "category_means", "classified_by", "note", "credit", "remark", "pdf_check"];
const out = [line(HEAD)], count: Record<string, number> = {};
for (const { cells } of rows) {
  const r = Object.fromEntries(names.map((n, i) => [n, (cells[i] ?? "").trim()])) as Record<string, string>, e = toEntry(r);
  const f = (t: string) => plainVerbs(withNames(t, "article A", "article B"));
  const held = e.held, fal = e.category === "fal";
  const name = held ? "Held for a further check" : fal ? "False match" : PART[e.category].name;
  count[name] = (count[name] ?? 0) + 1;
  out.push(line([r.id, r.case ?? r["\uFEFFcase"], r.pmc_A, r.figure_A, r.title_A, r.pmc_B, r.figure_B, r.title_B,
    held ? "" : r.final_category, name, held ? "" : fal ? "The two images are not the same picture, or share only a template or background." : PART[e.category].means,
    held ? "" : BY[e.judge], held ? "" : f(e.note), held ? "" : f(e.credit), held ? "" : f(e.caveat), PDF[r.pdf_check ?? ""] ?? ""]));
}
const target = resolve("../data/public");
mkdirSync(target, { recursive: true });
writeFileSync(join(target, "dejavu_pairs.csv"), out.join(""));
console.log(`${rows.length} pairs written from DejaVu_Final.csv ${sha.slice(0, 12)}…`);
for (const [k, v] of Object.entries(count)) console.log(`  ${k.padEnd(26)} ${v}`);
