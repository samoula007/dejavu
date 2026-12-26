// Pure helpers of the importer: no files, no network, so they are easy to test.
import type { Alteration, Article, Patient, Tier } from "./types.ts";

export function readData(line: string): { items: unknown[] } | null {
  const prefix = "const DATA=";
  if (!line.startsWith(prefix)) return null;
  const body = line.slice(prefix.length).trimEnd().replace(/;$/, "");
  const data: unknown = JSON.parse(body);
  if (typeof data !== "object" || data === null || !Array.isArray((data as { items?: unknown }).items))
    throw new Error("DATA has no items array");
  return data as { items: unknown[] };
}

export function toTier(t: string): Tier {
  if (t === "strong" || t === "layout") return t;
  if (t === "review") return "weaker";
  throw new Error(`Unknown tier "${t}"`);
}

/** "horizontal reflection + rotation 12° + cropping" becomes ["mirrored", "rotated", "cropped"]. */
export function toAlterations(transform: string, inverted: boolean): Alteration[] {
  const out = new Set<Alteration>();
  for (const raw of transform.split(" + ")) {
    const p = raw.trim();
    if (p.startsWith("none") || p === "") continue;
    if (p.includes("reflection")) out.add("mirrored");
    else if (p.startsWith("rotation")) out.add("rotated");
    else if (p.startsWith("cropping")) out.add("cropped");
    else if (p.startsWith("unequal")) out.add("stretched");
    else if (p.startsWith("contrast")) out.add("inverted");
    else throw new Error(`Unknown alteration "${p}"`);
  }
  if (inverted) out.add("inverted");
  return out.size ? [...out] : ["none"];
}

export function toLicense(s: string | null | undefined): string {
  const t = (s ?? "").trim();
  if (!t) return "not stated";
  if (/^cc/i.test(t)) return t.toUpperCase();
  return t.toLowerCase();
}

export interface RawArticle {
  id: string; title: string; journal: string; date: string; doi?: string | null; pmid?: string | null;
  authors?: string[]; countries?: string[]; license?: string; abstract?: string; label?: string; caption?: string;
  patients?: { age: number | null; sex: string | null }[];
}

const text = (s: string | null | undefined) => (s ?? "").replace(/\s+/g, " ").trim();

export function toArticle(a: RawArticle): Article {
  const year = Number(a.date.slice(0, 4));
  if (!/^PMC\d+$/.test(a.id) || !Number.isInteger(year) || year < 1900) throw new Error(`Bad article ${a.id} (${a.date})`);
  return {
    id: a.id, title: text(a.title) || "Untitled article", journal: text(a.journal) || "Unknown journal", date: a.date, year,
    doi: a.doi || null, pmid: a.pmid || null, authors: a.authors ?? [], countries: a.countries ?? [],
    license: toLicense(a.license), abstract: text(a.abstract) || null,
    patients: (a.patients ?? []).map((p): Patient => ({ age: p.age, sex: p.sex })),
  };
}

/** Rows of a CSV file with the line each one starts on. Cells may contain quotes, commas and line breaks. */
export function parseCsvRows(src: string): { cells: string[]; line: number }[] {
  const rows: { cells: string[]; line: number }[] = [];
  let row: string[] = [], cell = "", quoted = false, line = 1, start = 1;
  const end = () => { row.push(cell.replace(/\r$/, "")); if (row.length > 1 || row[0]) rows.push({ cells: row, line: start }); row = []; cell = ""; };
  for (let i = 0; i < src.length; i++) {
    const c = src[i]!;
    if (c === "\n") line++;
    if (quoted) {
      if (c === '"') { if (src[i + 1] === '"') { cell += '"'; i++; } else quoted = false; } else cell += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n") { end(); start = line; }
    else cell += c;
  }
  if (cell || row.length) end();
  return rows;
}
export function parseCsv(src: string): Record<string, string>[] {
  const [head, ...rows] = parseCsvRows(src);
  return rows.map((r) => Object.fromEntries((head?.cells ?? []).map((h, i) => [h, r.cells[i] ?? ""])));
}

/** 95% Wilson interval for a proportion. */
export function wilson(k: number, n: number): [number, number] {
  const z = 1.959964, p = k / n, d = 1 + (z * z) / n;
  const mid = p + (z * z) / (2 * n), half = z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n));
  return [(mid - half) / d, (mid + half) / d];
}
