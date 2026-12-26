// One filter state, three uses: the URL, the form and the database query.
import { JUDGES, KINDS, PARTS, partNo, type Judge, type Kind, type Part } from "./parts.ts";
import { ALTERATIONS, STATUSES, TIERS, type Alteration, type Status, type Tier } from "./types.ts";

export const SORTS = { part: "by category", strongest: "by number of landmarks", newest: "newest first", oldest: "oldest first", gap: "by time apart", title: "by title", journal: "by journal" } as const;
export type Sort = keyof typeof SORTS;
export const PAGE_SIZE = { gallery: 36, table: 100 } as const;

export interface Filters {
  q: string; cat: Part[]; kind: "" | Kind; judge: "" | Judge; tier: Tier[]; status: Status[]; change: Alteration[];
  from: number | null; to: number | null; journal: string; country: string;
  authors: "" | "shared" | "none"; min: number | null; max: number | null;
  group: "" | "small" | "large" | number; article: string;
  sort: Sort; view: "gallery" | "table"; page: number;
}
export const EMPTY: Filters = { q: "", cat: [], kind: "", judge: "", tier: [], status: [], change: [], from: null, to: null, journal: "", country: "", authors: "", min: null, max: null, group: "", article: "", sort: "part", view: "gallery", page: 1 };

export type RawParams = Record<string, string | string[] | undefined>;

export function parseFilters(p: RawParams): Filters {
  const one = (k: string) => { const v = p[k]; return (Array.isArray(v) ? v[0] : v)?.trim().slice(0, 200) ?? ""; };
  const many = <T extends string>(k: string, allowed: readonly T[]): T[] => {
    const v = p[k], got = new Set((Array.isArray(v) ? v : [v ?? ""]).flatMap((s) => s.split(",")));
    return allowed.filter((a) => got.has(a));
  };
  const int = (k: string, lo: number, hi: number) => { const s = one(k); if (!/^\d{1,6}$/.test(s)) return null; const n = Number(s); return n >= lo && n <= hi ? n : null; };
  const g = one("group"), a = one("authors"), s = one("sort"), art = one("article");
  return {
    q: one("q"), cat: many("cat", PARTS), kind: Object.hasOwn(KINDS, one("kind")) ? (one("kind") as Kind) : "", judge: Object.hasOwn(JUDGES, one("judge")) ? (one("judge") as Judge) : "", tier: many("tier", TIERS), status: many("status", STATUSES), change: many("change", ALTERATIONS),
    from: int("from", 1900, 2100), to: int("to", 1900, 2100), journal: one("journal"), country: one("country"),
    authors: a === "shared" || a === "none" ? a : "", min: int("min", 0, 2000), max: int("max", 0, 2000),
    group: g === "small" || g === "large" ? g : /^\d{1,9}$/.test(g) ? Number(g) : "", article: /^PMC\d{1,12}$/.test(art) ? art : "",
    sort: Object.hasOwn(SORTS, s) ? (s as Sort) : "part", view: one("view") === "table" ? "table" : "gallery", page: int("page", 1, 100000) ?? 1,
  };
}

/** Shortest query string for a state: defaults are left out, so equal states share one URL. */
export function toQuery(f: Partial<Filters>): string {
  const u = new URLSearchParams();
  for (const k of Object.keys(EMPTY) as (keyof Filters)[]) {
    const v = f[k];
    if (v === undefined || v === null || v === "" || v === EMPTY[k] || (Array.isArray(v) && !v.length)) continue;
    u.set(k, Array.isArray(v) ? v.join(",") : String(v));
  }
  return u.toString().replaceAll("%2C", ",");
}
export const href = (f: Partial<Filters>) => { const q = toQuery(f); return q ? `/findings?${q}` : "/findings"; };
export const isFiltered = (f: Filters) => toQuery({ ...f, sort: EMPTY.sort, view: EMPTY.view, page: 1 }) !== "";

/** Every word must appear; the start of a word is enough. */
export function toFts(q: string): string | null {
  const words = q.replace(/https?:\/\/(dx\.)?doi\.org\//gi, "").replaceAll('"', " ").replaceAll("\0", "").split(/\s+/).filter((w) => /[\p{L}\p{N}]/u.test(w)).slice(0, 12);
  return words.length ? words.map((w) => `"${w}"*`).join(" ") : null;
}

type Param = string | number;
export interface Where { sql: string; params: Param[] }

export function where(f: Filters, skip?: "kind" | "cat" | "tier" | "status" | "change"): Where {
  const c: string[] = [], params: Param[] = [];
  const add = (sql: string, ...p: Param[]) => { c.push(sql); params.push(...p); };
  const inList = (col: string, v: string[]) => add(`${col} IN (${v.map(() => "?").join(",")})`, ...v);
  if (f.q) { const m = toFts(f.q); if (m) add("m.rid IN (SELECT rowid FROM matches_fts WHERE matches_fts MATCH ?)", m); else add("0"); }
  if (f.cat.length && skip !== "cat") add(`m.part IN (${f.cat.map(() => "?").join(",")})`, ...f.cat.map(partNo));
  if (f.judge) add("m.judge=?", f.judge);
  if (f.kind && skip !== "kind") add("m.kind=?", f.kind);
  if (f.tier.length && skip !== "tier") inList("m.tier", f.tier);
  if (f.status.length && skip !== "status") inList("m.status", f.status);
  // Column names come from the fixed ALTERATIONS list, never from the visitor.
  if (f.change.length && skip !== "change") add(`(${f.change.map((a) => `m.${a}=1`).join(" OR ")})`);
  if (f.from !== null) add("m.l_year>=?", f.from);
  if (f.to !== null) add("m.l_year<=?", f.to);
  if (f.journal) add("(m.e_journal=? COLLATE NOCASE OR m.l_journal=? COLLATE NOCASE)", f.journal, f.journal);
  if (f.country) add("m.rid IN (SELECT rid FROM match_countries WHERE country=?)", f.country);
  if (f.authors === "shared") add("m.n_shared>0");
  if (f.authors === "none") add("m.n_shared=0");
  if (f.min !== null) add("m.months>=?", f.min);
  if (f.max !== null) add("m.months<=?", f.max);
  if (f.group === "small") add("m.grp_articles<=5");
  if (f.group === "large") add("m.grp_articles>5");
  if (typeof f.group === "number") add("m.grp=?", f.group);
  if (f.article) add("m.rid IN (SELECT rid FROM match_articles WHERE article=?)", f.article);
  return { sql: c.length ? `WHERE ${c.join(" AND ")}` : "", params };
}

export const ORDER: Record<Sort, string> = {
  part: "m.part, m.keypoints DESC, m.rid", strongest: "m.keypoints DESC, m.rid", newest: "m.l_date DESC, m.rid", oldest: "m.l_date, m.rid", gap: "m.months DESC, m.rid",
  title: "m.l_title COLLATE NOCASE, m.rid", journal: "m.l_journal COLLATE NOCASE, m.rid",
};
