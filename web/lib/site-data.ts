// Turns imported matches plus content.yaml into the site's database. Hidden matches are left out completely.
import { makeDecider, type ContentFile } from "./content.ts";
import { kindOf, plainVerbs, withNames, type Entry } from "./freeze.ts";
import { EXAMPLES, partNo, SHOWN, type Category, type Review, type Verdict } from "./parts.ts";
import { statistics, type Frame } from "./statistics.ts";
import { SCHEMA } from "./schema.ts";
import type { Article, Facts, ImportedMatch, Status } from "./types.ts";

type Value = string | number | null;
const quote = (v: Value) => (v === null ? "NULL" : typeof v === "number" ? String(v) : `'${v.replaceAll("\0", "").replaceAll("'", "''")}'`);
const insert = (table: string, values: Value[], cols = "") => `INSERT INTO ${table}${cols} VALUES(${values.map(quote).join(",")});`;

/** Short rows go in together: far fewer statements, each well under D1's 100 KB limit. */
function insertMany(table: string, rows: Value[][]): string[] {
  const out: string[] = [];
  for (let i = 0; i < rows.length; i += 400) out.push(`INSERT INTO ${table} VALUES${rows.slice(i, i + 400).map((r) => `(${r.map(quote).join(",")})`).join(",")};`);
  return out;
}

export interface Built { sql: string[]; images: Set<string>; thumbs: Set<string>; shown: number; hidden: number; byStatus: Record<Status, number>; byPart: Partial<Record<Category, number>>; held: number; withheld: number; opener: string | null }

export function buildSite(matches: Iterable<ImportedMatch>, articles: Map<string, Article>, facts: Facts, content: ContentFile, builtOn: string, freeze: { entries: Map<string, Entry>; review: Review } | null = null, frame: Frame | null = null): Built {
  const decide = makeDecider(content);
  const shown: { m: ImportedMatch; status: Status; entry: Entry | null }[] = [], byPart: Built["byPart"] = {};
  const byStatus: Record<Status, number> = { unreviewed: 0, confirmed: 0, false_positive: 0 };
  let hidden = 0, held = 0;
  for (const m of matches) {
    const e = articles.get(m.earlier.article)!, l = articles.get(m.later.article)!;
    const found = freeze?.entries.get(m.id) ?? null, manual = content.category.get(m.id);
    const entry: Entry | null = manual ? { ...(found ?? { judge: "human" as const, by: null, note: "", credit: "", caveat: "", held: false, text: "", a: m.earlier.article }), category: manual } : found;
    const d = decide({ id: m.id, tier: m.tier, articles: [e.id, l.id], licences: [e.license, l.license], category: entry?.category ?? null });
    // The study asks for one more check of these. Naming one under `show` in content.yaml brings it back.
    if (entry?.held && d.shown && !content.show.some((r) => r.value === m.id)) { held++; hidden++; continue; }
    if (!d.shown) { hidden++; continue; }
    byStatus[d.status]++;
    if (entry) byPart[entry.category] = (byPart[entry.category] ?? 0) + 1;
    shown.push({ m, status: d.status, entry });
  }
  // Private plates lose their images here, so no address of one reaches the database or the upload. The same image on another plate goes too.
  const secret = new Set(shown.filter((s) => content.private.has(s.m.id)).flatMap(({ m }) => [m.earlier, m.later].flatMap((s) => [s.img.key, s.aligned.key])));
  const bare = (s: ImportedMatch["earlier"]) => ({ ...s, img: { ...s.img, key: "" }, aligned: { ...s.aligned, key: "" } });
  for (const s of shown) if ([s.m.earlier, s.m.later].some((x) => secret.has(x.img.key) || secret.has(x.aligned.key))) s.m = { ...s.m, earlier: bare(s.m.earlier), later: bare(s.m.later), points: [] };
  const withheld = shown.filter((s) => !s.m.earlier.img.key).length;
  const groups = new Map<number, Set<string>>();
  for (const { m } of shown) if (m.cluster !== null) {
    const g = groups.get(m.cluster) ?? new Set<string>();
    g.add(m.earlier.article).add(m.later.article);
    groups.set(m.cluster, g);
  }
  const sql: string[] = [], images = new Set<string>(), thumbs = new Set<string>(), usedArticles = new Set<string>();
  const countryRows: Value[][] = [], articleRows: Value[][] = [];
  // Plate numbers: by part, then from the strongest match to the weakest, the usual order of the plates page.
  const rank = (s: (typeof shown)[number]) => partNo(s.entry?.category ?? "none"), numbers = new Map(shown.map((s, i) => ({ s, i })).sort((a, b) => rank(a.s) - rank(b.s) || b.s.m.keypoints - a.s.m.keypoints || a.i - b.i).map(({ s }, i) => [s.m.id, i + 1]));
  shown.forEach(({ m, status, entry }, i) => {
    const rid = i + 1, e = articles.get(m.earlier.article)!, l = articles.get(m.later.article)!;
    const has = (a: string) => (m.alterations.includes(a as never) ? 1 : 0);
    for (const s of [m.earlier, m.later]) { if (s.img.key) { images.add(s.img.key).add(s.aligned.key); thumbs.add(s.img.key); } usedArticles.add(s.article); }
    sql.push(insert("matches", [rid, m.id, numbers.get(m.id)!, m.tier, status, content.notes.get(m.id) ?? null, partNo(entry?.category ?? "none"), entry?.judge ?? null,
      entry && JSON.stringify({ category: entry.category, judge: entry.judge, by: entry.by, ...named(entry, e, l), first: entry.a === l.id ? "later" : "earlier" } satisfies Verdict),
      kindOf(entry?.text ?? "", `${m.earlier.caption} ${m.later.caption}`), e.id, l.id, e.title, l.title, e.journal, l.journal, e.date, l.date, l.year,
      m.earlier.img.key, m.later.img.key, +(m.earlier.img.w / m.earlier.img.h).toFixed(4), +(m.later.img.w / m.later.img.h).toFixed(4),
      m.monthsApart, m.authorsKnown ? m.sharedAuthors.length : null, m.keypoints,
      has("cropped"), has("rotated"), has("mirrored"), has("stretched"), has("inverted"), has("none"),
      m.cluster, m.cluster === null ? 2 : groups.get(m.cluster)!.size, JSON.stringify(m)]));
    for (const c of new Set([...e.countries, ...l.countries])) countryRows.push([c, rid]);
    for (const a of new Set([e.id, l.id])) articleRows.push([a, rid]);
    const body = [e, l].map((a) => [a.title, a.journal, a.id, a.doi ?? "", a.pmid ?? "", a.authors.join(" ; ")].join(" | ")).join(" | ") + ` | ${m.id}`;
    sql.push(insert("matches_fts", [rid, body], "(rowid, body)"));
  });
  for (const id of usedArticles) { const a = articles.get(id)!; sql.push(insert("articles", [a.id, a.title, a.journal, a.date, a.year, content.notes.get(a.id) ?? null, JSON.stringify(a)])); }
  sql.push(...insertMany("match_countries", countryRows), ...insertMany("match_articles", articleRows), ...insertMany("images", [...images].map((k) => [k])));

  const byId = new Map(shown.map((s) => [s.m.id, s]));
  const usable = (s: { m: ImportedMatch; status: Status; entry: Entry | null }) => s.m.earlier.img.key !== "" && s.status !== "false_positive" && (!s.entry || EXAMPLES.includes(s.entry.category));
  const best = (f: (s: { m: ImportedMatch; status: Status; entry: Entry | null }) => boolean) =>
    shown.filter(f).reduce<ImportedMatch | null>((top, s) => (!top || s.m.keypoints > top.keypoints ? s.m : top), null)?.id ?? null;
  const picked = (id: string | null) => (id && byId.has(id) ? id : null);
  const opener = picked(content.home.opener)
    ?? best((s) => s.m.tier === "strong" && usable(s) && Math.abs(s.m.rotation) >= 10 && !s.m.alterations.includes("mirrored") && s.m.moving === "later")
    ?? best((s) => s.m.tier === "strong" && usable(s));
  sql.push(insert("facts", ["study", JSON.stringify(facts)]), insert("facts", ["home", JSON.stringify({ opener })]), insert("facts", ["built", JSON.stringify(builtOn)]), insert("facts", ["review", JSON.stringify(freeze?.review ?? null)]),
    insert("facts", ["statistics", JSON.stringify(frame && statistics(shown.flatMap(({ m, entry }) => (entry ? [{ earlier: m.earlier.article, later: m.later.article, category: entry.category, months: m.monthsApart, sharedAuthors: m.sharedAuthors.length, sameJournal: m.sameJournal, kind: kindOf(entry.text, `${m.earlier.caption} ${m.later.caption}`), changes: m.alterations, journal: articles.get(m.later.article)!.journal }] : [])), frame, SHOWN))]));
  return { sql: [SCHEMA.trim(), ...sql], images, thumbs, shown: shown.length, hidden, byStatus, byPart, held, withheld, opener };
}

/** The three texts of a note with the first authors' names in place of A and B. */
function named(entry: Entry, e: Article, l: Article): { note: string; credit: string; caveat: string } {
  const last = (x: Article) => x.authors[0]?.trim().split(/\s+/).at(-1) ?? "", [x, y] = [last(e), last(l)], same = !x || !y || x === y;
  const early = !same ? x : x && e.year !== l.year ? `${x} ${e.year}` : "the earlier article", late = !same ? y : y && e.year !== l.year ? `${y} ${l.year}` : "the later article";
  const [a, b] = entry.a === l.id ? [late, early] : [early, late], f = (t: string) => plainVerbs(withNames(t, a, b));
  return { note: f(entry.note), credit: f(entry.credit), caveat: f(entry.caveat) };
}
