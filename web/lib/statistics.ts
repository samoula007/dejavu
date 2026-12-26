// The numbers on the statistics page. The unit is the pair of articles, so an article that shares many pictures counts once.
import { wilson } from "./parse.ts";
import type { Category, Kind } from "./parts.ts";
import type { Alteration } from "./types.ts";

export interface Rate { n: number; of: number; low: number; high: number }
export interface Spread { median: number; from: number; to: number }
export interface Statistics {
  plates: number; pairs: number; articles: number; since: number; until: number;
  /** Later articles that print an image again, against every case report searched in the same years. */
  overall: Rate; years: (Rate & { year: number })[];
  parts: { category: Category; pairs: number; plates: number; interval: Spread | null; sharedAuthors: number; sameJournal: number }[];
  interval: Spread | null; /** Pairs in each quarter of a year, up to five years. */ quarters: number[];
  /** Pairs that share 1, 2 to 4, 5 to 9, and 10 or more pictures. */
  pictures: number[];
  journals: (Rate & { name: string })[]; journalMinimum: number; journalFound: number;
  kinds: { kind: Kind; n: number }[]; kindsKnown: number;
  changes: { change: Alteration; n: number }[];
}
export interface Counted { earlier: string; later: string; category: Category; months: number | null; sharedAuthors: number; sameJournal: boolean; kind: Kind | null; changes: Alteration[]; journal: string }
/** All case reports searched: how many per year and per journal, and where each article of a match belongs. */
export interface Frame { years: Map<number, number>; journals: Map<string, number>; article: Map<string, { year: number; journal: string }> }

const MINIMUM = 1000, FOUND = 10, TOP = 15;
const rate = (n: number, of: number): Rate => { const [low, high] = wilson(n, of); return { n, of, low, high }; };
export function spread(values: number[]): Spread | null {
  if (!values.length) return null;
  const s = [...values].sort((a, b) => a - b), at = (q: number) => { const x = (s.length - 1) * q, i = Math.floor(x); return s[i]! + (s[Math.min(i + 1, s.length - 1)]! - s[i]!) * (x - i); };
  return { median: at(0.5), from: at(0.25), to: at(0.75) };
}

export function statistics(items: Counted[], frame: Frame, order: readonly Category[]): Statistics {
  const key = (i: Counted) => [i.earlier, i.later].sort().join(), group = (list: Counted[]) => { const m = new Map<string, Counted[]>(); for (const i of list) m.set(key(i), [...(m.get(key(i)) ?? []), i]); return m; };
  const pairs = group(items), months = (g: Map<string, Counted[]>) => [...g.values()].flatMap(([p]) => (p!.months === null ? [] : [p!.months])), share = (g: Map<string, Counted[]>, f: (i: Counted) => boolean) => [...g.values()].filter(([p]) => f(p!)).length / Math.max(1, g.size);
  const later = new Map(items.map((i) => [i.later, i])), placed = [...later.keys()].flatMap((id) => { const a = frame.article.get(id); return a ? [{ id, ...a }] : []; });
  const since = Math.min(...placed.map((a) => a.year)), until = Math.max(...frame.years.keys()), span = [...frame.years].filter(([y]) => y >= since).sort(([a], [b]) => a - b);
  const quarters = Array.from({ length: 20 }, () => 0);
  for (const m of months(pairs)) quarters[Math.min(19, Math.floor(m / 3))]!++;
  const count = <T>(list: T[]) => { const m = new Map<T, number>(); for (const x of list) m.set(x, (m.get(x) ?? 0) + 1); return [...m].sort((a, b) => b[1] - a[1]); };
  // Journals are counted under the study's abbreviation and shown under the full name most of their articles carry.
  const byJournal = new Map<string, string[]>();
  for (const a of placed) byJournal.set(a.journal, [...(byJournal.get(a.journal) ?? []), later.get(a.id)!.journal]);
  const sizes = [...pairs.values()].map((p) => p.length), kinds = count(items.flatMap((i) => (i.kind ? [i.kind] : [])));
  return {
    plates: items.length, pairs: pairs.size, articles: new Set(items.flatMap((i) => [i.earlier, i.later])).size, since, until,
    overall: rate(placed.length, span.reduce((t, [, n]) => t + n, 0)), years: span.map(([year, of]) => ({ year, ...rate(placed.filter((a) => a.year === year).length, of) })),
    parts: order.flatMap((category) => { const list = items.filter((i) => i.category === category), g = group(list); return list.length ? [{ category, pairs: g.size, plates: list.length, interval: spread(months(g)), sharedAuthors: share(g, (i) => i.sharedAuthors > 0), sameJournal: share(g, (i) => i.sameJournal) }] : []; }),
    interval: spread(months(pairs)), quarters, pictures: [sizes.filter((n) => n === 1), sizes.filter((n) => n > 1 && n < 5), sizes.filter((n) => n > 4 && n < 10), sizes.filter((n) => n > 9)].map((l) => l.length),
    journals: [...byJournal].flatMap(([j, names]) => { const of = frame.journals.get(j) ?? 0; return of >= MINIMUM && names.length >= FOUND ? [{ name: count(names)[0]![0], ...rate(names.length, of) }] : []; }).sort((a, b) => b.n / b.of - a.n / a.of).slice(0, TOP), journalMinimum: MINIMUM, journalFound: FOUND,
    kinds: kinds.map(([kind, n]) => ({ kind, n })), kindsKnown: kinds.reduce((t, [, n]) => t + n, 0),
    changes: count(items.flatMap((i) => i.changes)).map(([change, n]) => ({ change, n })),
  };
}
