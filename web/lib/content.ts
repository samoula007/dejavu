// Reads content.yaml: which matches are shown, their status and notes.
import { LineCounter, parseDocument } from "yaml";
import { CATEGORIES, type Category } from "./parts.ts";
import { STATUSES, TIERS, type ImportedMatch, type Status, type Tier } from "./types.ts";

/** The most specific rule wins: match, then article, then status, then part, then licence, then tier. */
const LEVELS = ["match", "article", "status", "part", "licence", "tier"] as const;
type Level = (typeof LEVELS)[number];
interface Rule { level: Level; value: string }

export interface ContentFile {
  /** Matches shown without their images, to protect a patient. */
  private: Set<string>;
  hide: Rule[]; show: Rule[]; status: Record<Status, Rule[]>;
  notes: Map<string, string>;
  category: Map<string, Category>;
  /** Matches classified by the model that a person has since checked. */
  reviewed: Set<string>;
  home: { opener: string | null };
}
export interface Known { matches: Set<string>; articles: Set<string>; licences: Set<string> }
export class ContentError extends Error {
  problems: string[];
  constructor(problems: string[]) { super(`content.yaml has ${problems.length} problem(s):\n- ${problems.join("\n- ")}`); this.problems = problems; }
}

const KEYS = ["hide", "private", "reviewed", "show", "confirmed", "false_positive", "unreviewed", "category", "notes", "home"];

export function parseContent(src: string, known: Known): ContentFile {
  const problems: string[] = [], lines = new LineCounter();
  const doc = parseDocument(src, { lineCounter: lines, schema: "failsafe" });
  if (doc.errors.length) throw new ContentError(doc.errors.map((e) => e.message));
  const root = (doc.toJS() ?? {}) as unknown;
  if (typeof root !== "object" || root === null || Array.isArray(root)) throw new ContentError(["the file must contain sections such as hide: and notes:"]);
  const data = root as Record<string, unknown>;
  for (const k of Object.keys(data)) if (!KEYS.includes(k)) problems.push(`unknown section "${k}". Use one of: ${KEYS.join(", ")}`);
  const where = (s: string) => { const at = src.split("\n").findIndex((l) => !l.trimStart().startsWith("#") && l.includes(s)); return at < 0 ? "" : ` (line ${at + 1})`; };

  const toRule = (v: string, statusRule: boolean): Rule | null => {
    if (/^\d+-\d+$/.test(v)) { if (known.matches.has(v)) return { level: "match", value: v }; }
    else if (/^PMC\d+$/.test(v)) { if (known.articles.has(v)) return { level: "article", value: v }; }
    else if ((TIERS as readonly string[]).includes(v)) return { level: "tier", value: v };
    else if (v.startsWith("licence ")) { const l = v.slice(8).trim(); if (known.licences.has(l)) return { level: "licence", value: l }; }
    else if (v.startsWith("part ")) { const c = v.slice(5).trim(); if ((CATEGORIES as readonly string[]).includes(c)) return { level: "part", value: c }; }
    else if (!statusRule && (STATUSES as readonly string[]).includes(v)) return { level: "status", value: v };
    problems.push(`"${v}" is not a known match ID, article, tier${statusRule ? "" : ", status"}, part or licence${where(v)}`);
    return null;
  };
  const list = (key: string, statusRule: boolean): Rule[] => {
    const v = data[key];
    if (v === undefined || v === null || v === "") return [];
    if (!Array.isArray(v)) { problems.push(`"${key}" must be a list, one entry per line starting with "- "`); return []; }
    return v.map((e) => toRule(String(e).trim(), statusRule)).filter((r) => r !== null);
  };
  const map = (key: string): [string, string][] => {
    const v = data[key];
    if (v === undefined || v === null || v === "") return [];
    if (typeof v !== "object" || Array.isArray(v)) { problems.push(`"${key}" must be written as "name: text"`); return []; }
    return Object.entries(v).map(([k, t]) => [k, String(t ?? "").trim()]);
  };

  const faces = list("private", true);
  for (const r of faces) if (r.level !== "match") problems.push(`"private" takes match IDs only, not "${r.value}"${where(r.value)}`);
  const checked = list("reviewed", true);
  for (const r of checked) if (r.level !== "match") problems.push(`"reviewed" takes match IDs only, not "${r.value}"${where(r.value)}`);
  const file: ContentFile = {
    reviewed: new Set(checked.map((r) => r.value)),
    private: new Set(faces.map((r) => r.value)),
    hide: list("hide", false), show: list("show", false),
    status: { confirmed: list("confirmed", true), false_positive: list("false_positive", true), unreviewed: list("unreviewed", true) },
    notes: new Map(), category: new Map(), home: { opener: null },
  };
  for (const [k, t] of map("notes")) {
    if (!known.matches.has(k) && !known.articles.has(k)) problems.push(`note for unknown match or article "${k}"${where(k)}`);
    else if (t) file.notes.set(k, t);
  }
  for (const [k, c] of map("category")) {
    if (!known.matches.has(k)) problems.push(`category for unknown match "${k}"${where(k)}`);
    else if (!(CATEGORIES as readonly string[]).includes(c)) problems.push(`"${c}" is not a category${where(k)}. Use one of: ${CATEGORIES.join(", ")}`);
    else file.category.set(k, c as Category);
  }
  for (const [k, id] of map("home")) {
    if (k !== "opener") problems.push(`"home" has only opener, not "${k}"`);
    else if (id && !known.matches.has(id)) problems.push(`home ${k}: unknown match "${id}"${where(id)}`);
    else file.home[k] = id || null;
  }
  const same = (x: Rule) => (y: Rule) => x.level === y.level && x.value === y.value;
  for (const h of file.hide) if (file.show.some(same(h))) problems.push(`"${h.value}" is listed under both hide and show`);
  for (let i = 0; i < STATUSES.length; i++) for (let j = i + 1; j < STATUSES.length; j++)
    for (const r of file.status[STATUSES[i]!]) if (file.status[STATUSES[j]!].some(same(r))) problems.push(`"${r.value}" is listed under both ${STATUSES[i]} and ${STATUSES[j]}`);
  if (problems.length) throw new ContentError([...new Set(problems)]);
  return file;
}

type Subject = Pick<ImportedMatch, "id" | "tier"> & { articles: string[]; licences: string[]; category?: Category | null; reviewed?: Status };

/** Decides status and visibility for matches. Two articles that disagree at the same level: hiding wins. */
export function makeDecider(file: ContentFile) {
  const index = (rules: Rule[]) => {
    const m = new Map<Level, Set<string>>(LEVELS.map((l) => [l, new Set<string>()]));
    for (const r of rules) m.get(r.level)!.add(r.value);
    return (level: Level, values: string[]) => values.some((v) => m.get(level)!.has(v));
  };
  const hide = index(file.hide), show = index(file.show);
  const status = STATUSES.map((s) => [s, index(file.status[s])] as const);
  return (m: Subject): { shown: boolean; status: Status } => {
    const values = (l: Level, st: Status | null): string[] =>
      l === "match" ? [m.id] : l === "article" ? m.articles : l === "tier" ? [m.tier] : l === "part" ? (m.category ? [m.category] : []) : l === "licence" ? m.licences : st ? [st] : [];
    let st: Status = m.reviewed ?? "unreviewed"; // what the study says, unless this file says otherwise
    outer: for (const l of LEVELS) for (const [s, has] of status) if (has(l, values(l, null))) { st = s; break outer; }
    for (const l of LEVELS) {
      if (hide(l, values(l, st))) return { shown: false, status: st };
      if (show(l, values(l, st))) return { shown: true, status: st };
    }
    return { shown: true, status: st };
  };
}

export type { Tier };
