// Reads the exact licence of every article on the site, and any credit or licence printed with its figures, from PubMed Central.
// Writes licences.json, which scripts/content.ts applies. Downloads are kept in data/pmc and not fetched twice.
// Run after `npm run content`: node --no-warnings scripts/licences.ts, then `npm run content` again.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { readRights, type Rights } from "../lib/licences.ts";

const dir = resolve("data/pmc"), at = (id: string) => join(dir, `${id}.xml`);
mkdirSync(dir, { recursive: true });
const ids = new DatabaseSync("data/import.sqlite", { readOnly: true }).prepare("SELECT id FROM articles ORDER BY id").all().map((r) => r.id as string);
const shown = new Set(new DatabaseSync("data/site.sqlite", { readOnly: true }).prepare("SELECT id FROM articles").all().map((r) => r.id as string));
const old: Record<string, Rights> = existsSync("licences.json") ? JSON.parse(readFileSync("licences.json", "utf8")) : {};
const all = ids.filter((id) => shown.has(id) || id in old), todo = all.filter((id) => !existsSync(at(id)));
const batches = Array.from({ length: Math.ceil(todo.length / 40) }, (_, i) => todo.slice(i * 40, i * 40 + 40));
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
let next = 0;
// Three at a time and at most three a second, which is what PMC asks of clients without a key.
await Promise.all([0, 1, 2].map(async (k) => {
  await wait(k * 350);
  for (let i = next++; i < batches.length; i = next++) {
    const from = Date.now(), ask = batches[i]!;
    for (let tries = 1; ; tries++) {
      try {
        const r = await fetch(`https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=${ask.map((x) => x.slice(3)).join(",")}`, { signal: AbortSignal.timeout(90_000) });
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        for (const x of (await r.text()).split(/(?=<article[ >])/)) {
          const id = /<article-id pub-id-type="pmcid">(PMC\d+)</.exec(x)?.[1] ?? /<article-id pub-id-type="pmc(?:aid)?">(\d+)</.exec(x)?.[1]?.replace(/^/, "PMC");
          if (id && ask.includes(id)) writeFileSync(at(id), x);
        }
        break;
      } catch (e) { if (tries === 4) throw e; await wait(2000 * tries); }
    }
    await wait(Math.max(0, 1050 - (Date.now() - from)));
  }
}));
const out: Record<string, Rights> = {}, missing: string[] = [];
for (const id of all) { if (existsSync(at(id))) out[id] = readRights(readFileSync(at(id), "utf8")); else missing.push(id); }
writeFileSync("licences.json", `{\n${Object.entries(out).map(([k, v]) => `${JSON.stringify(k)}: ${JSON.stringify(v)}`).join(",\n")}\n}\n`);
const n = (f: (r: Rights) => boolean) => Object.values(out).filter(f).length;
console.log(`${Object.keys(out).length} articles: ${n((r) => !!r.url)} with a Creative Commons address, ${n((r) => !r.url)} without, ${n((r) => !!r.figures)} with a credit or licence on a figure. Not returned by PMC: ${missing.length}${missing.length ? ` (${missing.slice(0, 10).join(", ")})` : ""}.`);
