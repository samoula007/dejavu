import "server-only";
import { cache } from "react";
import { connection } from "next/server";
import { getCloudflareContext } from "@opennextjs/cloudflare";
import { EMPTY, ORDER, PAGE_SIZE, where, type Filters } from "./filters";
import { PARTS, partAt, type Judge, type Kind, type Part, type Review, type Verdict } from "./parts";
import type { Statistics } from "./statistics";
import type { Alteration, Article, Facts, ImportedMatch, Status, Tier, Withheld } from "./types";
import { ALTERATIONS } from "./types";

interface Stmt { bind(...v: unknown[]): Stmt; all<T>(): Promise<{ results: T[] }>; first<T>(): Promise<T | null> }
interface DB { prepare(q: string): Stmt; batch<T>(s: Stmt[]): Promise<{ results: T[] }[]> }
export interface StoredObject { body: ReadableStream; httpEtag: string }
export interface Env { DB: DB; BUCKET: { get(k: string): Promise<StoredObject | null> } }
/** Waiting for a real request keeps pages out of the build, so a content change shows without a new build. */
/** Plates looked at one by one and kept off the front page: open surgery, specimens, autopsies or blood. */
const HIDDEN_ON_FRONT: number[] = [754, 763, 1119, 1124, 1137, 1155, 1159, 1160, 1182, 1197, 1678, 1680, 1689, 1705, 1707, 1719, 1747, 1753, 2098];

export async function env(): Promise<Env> { await connection(); return (await getCloudflareContext({ async: true })).env as unknown as Env; }

export interface Row {
  id: string; no: number; tier: Tier; status: Status; earlier: string; later: string; e_title: string; l_title: string; e_journal: string; l_journal: string;
  e_date: string; l_date: string; e_img: string; l_img: string; e_ratio: number; l_ratio: number; months: number | null; n_shared: number | null;
  keypoints: number; part: number; judge: Judge | null; grp: number | null; grp_articles: number; note: string | null; withheld: Withheld | null;
}
const COLS = "m.id,m.no,m.tier,m.status,m.note,m.earlier,m.later,m.e_title,m.l_title,m.e_journal,m.l_journal,m.e_date,m.l_date,m.e_img,m.l_img,m.e_ratio,m.l_ratio,m.months,m.n_shared,m.keypoints,m.grp,m.grp_articles,m.part,m.judge,m.withheld";

export interface Facets { cat: Partial<Record<Part, number>>; kind: Partial<Record<Kind, number>>; tier: Partial<Record<Tier, number>>; status: Partial<Record<Status, number>>; change: Partial<Record<Alteration, number>> }

const byPart = (r: unknown) => Object.fromEntries((r as { results: { k: number; n: number }[] }).results.map((x) => [partAt(x.k), x.n])) as Partial<Record<Part, number>>;

export async function findMatches(f: Filters) {
  const { DB } = await env(), w = where(f), wt = where(f, "tier"), ws = where(f, "status"), wc = where(f, "change"), size = PAGE_SIZE[f.view];
  const wy = where({ ...f, from: null, to: null }), wp = where(f, "cat"), wk = where(f, "kind");
  const [count, rows, tier, status, change, years, parts, kinds] = await DB.batch<Record<string, never>>([
    DB.prepare(`SELECT count(*) n FROM matches m ${w.sql}`).bind(...w.params),
    DB.prepare(`SELECT ${COLS} FROM matches m ${w.sql} ORDER BY ${ORDER[f.sort]} LIMIT ? OFFSET ?`).bind(...w.params, size, (f.page - 1) * size),
    DB.prepare(`SELECT m.tier k, count(*) n FROM matches m ${wt.sql} GROUP BY 1`).bind(...wt.params),
    DB.prepare(`SELECT m.status k, count(*) n FROM matches m ${ws.sql} GROUP BY 1`).bind(...ws.params),
    DB.prepare(`SELECT ${ALTERATIONS.map((a) => `total(m.${a}) ${a}`).join(",")} FROM matches m ${wc.sql}`).bind(...wc.params),
    DB.prepare(`SELECT substr(m.l_date,1,7) month, count(*) n FROM matches m ${wy.sql} GROUP BY 1 ORDER BY 1`).bind(...wy.params),
    DB.prepare(`SELECT m.part k, count(*) n FROM matches m ${wp.sql} GROUP BY 1`).bind(...wp.params),
    DB.prepare(`SELECT m.kind k, count(*) n FROM matches m ${wk.sql ? `${wk.sql} AND` : "WHERE"} m.kind IS NOT NULL GROUP BY 1`).bind(...wk.params),
  ]);
  const group = (r: unknown) => Object.fromEntries((r as { results: { k: string; n: number }[] }).results.map((x) => [x.k, x.n]));
  const total = (count as unknown as { results: { n: number }[] }).results[0]!.n;
  return {
    total, pages: Math.max(1, Math.ceil(total / size)), rows: rows!.results as unknown as Row[], months: years!.results as unknown as { month: string; n: number }[],
    facets: { cat: byPart(parts), kind: group(kinds), tier: group(tier), status: group(status), change: change!.results[0] as unknown as Facets["change"] } as Facets,
  };
}

/** Takes the database as an argument because it runs while the response is already streaming, outside the request. */
export interface FullMatch { m: ImportedMatch; no: number; /** Place among the plates shown, which differs from the number when plates are kept back. */ at: number; kind: Kind | null; verdict: Verdict | null; status: Status; note: string | null; earlier: Article; later: Article; groupArticles: number; groupMatches: number }
export const getMatch = cache(async (id: string): Promise<FullMatch | null> => {
  if (!/^\d+-\d+$/.test(id)) return null;
  const { DB } = await env();
  const r = await DB.prepare(`SELECT m.json,m.no,(SELECT count(*) FROM matches p WHERE p.part<m.part OR (p.part=m.part AND (p.keypoints>m.keypoints OR (p.keypoints=m.keypoints AND p.rid<=m.rid)))) at,m.kind,m.status,m.note,m.verdict,m.grp_articles,e.json ej,l.json lj,(SELECT count(*) FROM matches g WHERE g.grp=m.grp) gm FROM matches m JOIN articles e ON e.id=m.earlier JOIN articles l ON l.id=m.later WHERE m.id=?`)
    .bind(id).first<{ json: string; no: number; at: number; kind: Kind | null; status: Status; verdict: string | null; note: string | null; grp_articles: number; ej: string; lj: string; gm: number }>();
  return r && { m: JSON.parse(r.json) as ImportedMatch, no: r.no, at: r.at, kind: r.kind, status: r.status, note: r.note, verdict: r.verdict ? (JSON.parse(r.verdict) as Verdict) : null, earlier: JSON.parse(r.ej) as Article, later: JSON.parse(r.lj) as Article, groupArticles: r.grp_articles, groupMatches: r.gm };
});

/** The matches before and after position `n` (counting from 1) in a filtered list. */
export async function neighbours(f: Filters, n: number) {
  const { DB } = await env(), w = where(f), start = Math.max(0, n - 2);
  const [rows, count] = await DB.batch<{ id: string; n: number }>([
    DB.prepare(`SELECT m.id FROM matches m ${w.sql} ORDER BY ${ORDER[f.sort]} LIMIT ? OFFSET ?`).bind(...w.params, n === 1 ? 2 : 3, start),
    DB.prepare(`SELECT count(*) n FROM matches m ${w.sql}`).bind(...w.params),
  ]);
  const ids = rows!.results.map((r) => r.id), at = n === 1 ? 0 : 1;
  return { current: ids[at] ?? null, previous: at ? ids[0]! : null, next: ids[at + 1] ?? null, total: count!.results[0]!.n };
}

export const getArticle = cache(async (id: string) => {
  if (!/^PMC\d+$/.test(id)) return null;
  const { DB } = await env();
  const r = await DB.prepare("SELECT json,note FROM articles WHERE id=?").bind(id).first<{ json: string; note: string | null }>();
  if (!r) return null;
  const w = where({ ...EMPTY, article: id });
  const [rows, n] = await DB.batch<never>([
    DB.prepare(`SELECT ${COLS} FROM matches m ${w.sql} ORDER BY ${ORDER.part} LIMIT 60`).bind(...w.params),
    DB.prepare(`SELECT count(*) n FROM matches m ${w.sql}`).bind(...w.params),
  ]);
  return { article: JSON.parse(r.json) as Article, note: r.note, rows: rows!.results as unknown as Row[], total: (n!.results as unknown as { n: number }[])[0]!.n };
});

export const getOverview = cache(async () => {
  const { DB } = await env();
  const [facts, tiers, statuses, articles, parts, judges] = await DB.batch<Record<string, never>>([
    DB.prepare("SELECT name,json FROM facts"),
    DB.prepare("SELECT tier k,count(*) n FROM matches GROUP BY 1"),
    DB.prepare("SELECT status k,count(*) n FROM matches GROUP BY 1"),
    DB.prepare("SELECT count(*) n FROM articles"),
    DB.prepare("SELECT part k, count(*) n FROM matches GROUP BY 1"),
    DB.prepare("SELECT judge k, count(*) n FROM matches WHERE judge IS NOT NULL GROUP BY 1"),
  ]);
  const f = Object.fromEntries((facts!.results as unknown as { name: string; json: string }[]).map((r) => [r.name, JSON.parse(r.json)]));
  const kv = (r: unknown) => Object.fromEntries((r as { results: { k: string; n: number }[] }).results.map((x) => [x.k, x.n]));
  const tier = { strong: 0, weaker: 0, layout: 0, ...kv(tiers) } as Record<Tier, number>;
  const sorted = (parts!.results as unknown as { k: number; n: number }[]).filter((p) => partAt(p.k) !== "none");
  return {
    /** How many plates each part holds. `classified` leaves out the plates nobody has sorted. */
    parts: PARTS.flatMap((p) => { const n = byPart(parts)[p]; return n ? [{ part: p, n }] : []; }),
    classified: sorted.reduce((t, p) => t + p.n, 0),
    judges: (judges!.results as unknown as { k: Judge; n: number }[]), statistics: f.statistics as Statistics | null, review: f.review as Review | null,
    study: f.study as Facts, home: f.home as { opener: string | null }, built: f.built as string,
    tier, status: { unreviewed: 0, confirmed: 0, false_positive: 0, ...kv(statuses) } as Record<Status, number>,
    shown: tier.strong + tier.weaker + tier.layout, articles: (articles!.results as unknown as { n: number }[])[0]!.n,
  };
});

/** For the front page: matches at least six months apart, a few from each part but the first, the best one of each group. */
export async function getSamples(n: number, not: string[] = []) {
  const { DB } = await env();
  return (await DB.prepare(`SELECT ${COLS} FROM (SELECT *, row_number() OVER (PARTITION BY part ORDER BY keypoints DESC, rid) k FROM matches a
    WHERE tier='strong' AND e_img!='' AND status!='false_positive' AND part NOT IN (1,8,9) AND months>=6 AND grp_articles<=5 AND ${CALM} AND id NOT IN (${not.map(() => "?").join(",") || "''"})
    AND rid=(SELECT g.rid FROM matches g WHERE g.grp=a.grp ORDER BY g.keypoints DESC,g.rid LIMIT 1)) m WHERE m.k<=4 ORDER BY m.part, m.k LIMIT ?`).bind(...not, n).all<Row>()).results;
}

const CALM = `no NOT IN (${HIDDEN_ON_FRONT.join(",") || "0"})`;

/** For the timeline: from each year, the strongest match, if possible with a twin from a later year, among repeated, reprinted and credited cases. */
export async function getPlates() {
  const { DB } = await env();
  return (await DB.prepare(`SELECT ${COLS},m.json FROM (SELECT *, row_number() OVER (PARTITION BY substr(e_date,1,4) ORDER BY l_year>CAST(substr(e_date,1,4) AS INTEGER) DESC, keypoints DESC, rid) k FROM matches
    WHERE tier='strong' AND e_img!='' AND status!='false_positive' AND part IN (4,5,6)  AND keypoints>=100 AND ${CALM}) m WHERE m.k=1 ORDER BY m.e_date`).all<Row & { json: string }>()).results;
}

export async function options() {
  const { DB } = await env();
  const [c, y] = await DB.batch<{ country: string; n: number; lo: number; hi: number }>([
    DB.prepare("SELECT country,count(*) n FROM match_countries GROUP BY 1 ORDER BY 1"), DB.prepare("SELECT min(l_year) lo,max(l_year) hi FROM matches"),
  ]);
  return { countries: c!.results.map((r) => ({ name: r.country, n: r.n })), years: [y!.results[0]?.lo ?? 0, y!.results[0]?.hi ?? 0] as [number, number] };
}
export async function journals(): Promise<string[]> {
  const { DB } = await env();
  return (await DB.prepare("SELECT e_journal j FROM matches UNION SELECT l_journal FROM matches ORDER BY 1").all<{ j: string }>()).results.map((r) => r.j);
}

/** Every journal and how many plates it appears in. Spellings that differ only in capitals count as one. */
export async function journalIndex(): Promise<{ name: string; n: number }[]> {
  const { DB } = await env();
  return (await DB.prepare("SELECT min(j) name, count(DISTINCT rid) n FROM (SELECT e_journal j, rid FROM matches UNION ALL SELECT l_journal, rid FROM matches) GROUP BY j COLLATE NOCASE").all<{ name: string; n: number }>()).results;
}

export async function kindIndex(): Promise<{ kind: Kind; n: number }[]> {
  const { DB } = await env();
  return (await DB.prepare("SELECT kind, count(*) n FROM matches WHERE kind IS NOT NULL GROUP BY 1 ORDER BY 2 DESC").all<{ kind: Kind; n: number }>()).results;
}
