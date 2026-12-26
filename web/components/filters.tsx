"use client";
import { useRouter } from "next/navigation";
import { useEffect, useOptimistic, useRef, useState, useTransition, type PointerEvent, type ReactNode } from "react";
import type { Facets } from "@/lib/db";
import { Choice } from "./choice";
import { EMPTY, href, SORTS, type Filters, type Sort } from "@/lib/filters";
import { KINDS, PART, PARTS, SHOWN, type Kind } from "@/lib/parts";
import { ALTERATIONS } from "@/lib/types";
import { num } from "@/lib/words";

interface Props { f: Filters; facets: Facets; months: { month: string; n: number }[]; countries: { name: string; n: number }[]; years: [number, number]; children: ReactNode; active: number; sorted: boolean }

const CAT = Object.fromEntries(PARTS.map((p) => [p, PART[p].name]));
const CHANGE = { cropped: "is cropped", rotated: "is turned", mirrored: "is mirrored", stretched: "is stretched", inverted: "is inverted", none: "looks the same" };
const GAPS = { "-12": "within a year", "12-36": "one to three years later", "36-": "more than three years later" };

/** The filters read as one sentence whose red words can be changed. */
export function FindingsFilters({ f: loaded, facets, months, countries, years, children, active, sorted }: Props) {
  // Shows a choice at once, before the server has answered.
  const [f, setF] = useOptimistic(loaded), router = useRouter(), [busy, start] = useTransition(), [journals, setJournals] = useState<string[] | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined), latest = useRef(loaded);
  useEffect(() => { latest.current = loaded; }, [loaded]);
  useEffect(() => () => clearTimeout(timer.current), []);
  const go = (change: Partial<Filters>) => {
    clearTimeout(timer.current);
    const next = (latest.current = { ...latest.current, ...change, page: 1 });
    start(() => { setF(next); router.push(href(next), { scroll: false }); });
  };
  const loadJournals = () => { if (!journals) fetch("/api/journals").then((r) => r.json() as Promise<string[]>).then(setJournals, () => setJournals([])); };

  const choice = (label: string, value: string, options: [string, string, number?][], pick: (v: string) => void, plain = "", tail = "") =>
    <Choice label={label} value={value} text={options.find(([v]) => v === value)?.[1] ?? value} changed={value !== plain} onPick={pick} tail={tail} options={options.map(([v, text, n]) => ({ value: v, text, n }))} />;
  const many = <K extends "cat" | "change">(key: K, label: string, all: readonly Filters[K][number][], words: Record<string, string>, any: string, tail = "") => {
    const v = f[key].join(","), some = f[key].length > 1 ? [[v, f[key].map((x) => words[x]).join(" or ")] as [string, string]] : [];
    return choice(label, v, [["", any], ...some, ...all.map((x): [string, string, number] => [x, words[x]!, (facets[key] as Record<string, number>)[x] ?? 0])], (x) => go({ [key]: x ? x.split(",") : [] }), "", tail);
  };
  const gap = f.min === null && f.max === null ? "" : `${f.min ?? ""}-${f.max ?? ""}`;
  const gapWords: [string, string][] = [["", "after any interval"], ...Object.entries(GAPS), ...(gap && !(gap in GAPS) ? [[gap, f.max === null ? `at least ${f.min} months later` : `${f.min ?? 0} to ${f.max} months later`] as [string, string]] : [])];

  return (
    <form action="/findings" method="get" role="search" onSubmit={(e) => { e.preventDefault(); const d = new FormData(e.currentTarget); go({ q: String(d.get("q") ?? "").trim() }); }}>
      <input key={`q${loaded.q === "" ? "" : "x"}`} type="search" name="q" defaultValue={f.q} maxLength={200} aria-label="Search by title, author, journal, DOI or PMCID" placeholder="Title, author, journal or DOI"
        className="column block border-0 border-b border-ink bg-transparent pb-1.5 text-center text-large placeholder:text-mute focus-visible:shadow-[0_2px_0_var(--color-ink)] focus-visible:outline-none"
        onChange={(e) => { const q = e.target.value.trim(); clearTimeout(timer.current); timer.current = setTimeout(() => go({ q }), 350); }} />
      <Years f={f} months={months} years={years} go={go} />
      <p className="column text-center text-large leading-[1.8]">
        Show {choice("Kind of picture", f.kind, [["", "every kind of picture"], ...Object.entries(KINDS).map(([k, t]): [string, string, number] => [k, t, facets.kind[k as Kind] ?? 0])], (v) => go({ kind: v as Filters["kind"] }))}{sorted && <> filed under {many("cat", "Category", SHOWN, CAT, "any category", ",")}</>} whose second printing {many("change", "Difference", ALTERATIONS, CHANGE, "may look different", ",")} published {choice("Interval", gap, gapWords, (v) => { const [lo, hi] = v.split("-"); go({ min: lo ? Number(lo) : null, max: hi ? Number(hi) : null }); })} by
        authors from {choice("Country", f.country, [["", "any country"], ...countries.map((c): [string, string, number] => [c.name, c.name, c.n])], (v) => go({ country: v }), "", ",")} {choice("Shared authors", f.authors, [["", "with or without a name in common"], ["shared", "with a name in common"], ["none", "with no name in common"]], (v) => go({ authors: v as Filters["authors"] }), "", ",")}{" "}
        in <Choice label="Journal" value={f.journal} text={f.journal || "any journal"} changed={f.journal !== ""} onOpen={loadJournals} onPick={(v) => go({ journal: v })} options={journals && [{ value: "", text: "any journal" }, ...journals.map((j) => ({ value: j, text: j }))]} /> and
        in {choice("Group size", String(f.group), [["", "a group of any size"], ["small", "a group of five articles or fewer"], ["large", "a group of more than five articles"], ...(typeof f.group === "number" ? [[String(f.group), `group ${f.group}`] as [string, string]] : [])], (v) => go({ group: v as Filters["group"] }), "", ",")} classified {choice("Classified", f.judge, [["", "by hand or by Astra"], ["human", "by hand"], ["astra", "by Astra"], ["both", "by hand and by Astra"]], (v) => go({ judge: v as Filters["judge"] }), "", ",")} sorted {choice("Order", f.sort, Object.entries(SORTS), (v) => go({ sort: v as Sort }), EMPTY.sort, ".")}
        {active > 0 && <> <button type="button" className="link min-h-8" onClick={() => go({ ...EMPTY, view: f.view })}>Start over</button></>}
      </p>
      <input type="hidden" name="view" value={f.view} />{f.article && <input type="hidden" name="article" value={f.article} />}
      <div aria-busy={busy} className={`mt-section transition-opacity ${busy ? "opacity-50" : ""}`}>{children}</div>
    </form>
  );
}

/** Every line is a month and its height the number of plates printed again in it. Click a year, or drag across several. */
function Years({ f, months, years, go }: { f: Filters; months: Props["months"]; years: [number, number]; go: (c: Partial<Filters>) => void }) {
  const [held, setHeld] = useState<[number, number] | null>(null), box = useRef<HTMLDivElement>(null);
  const all = Array.from({ length: Math.max(0, years[1] - years[0] + 1) }, (_, i) => years[0] + i), count = new Map(months.map((m) => [m.month, m.n])), top = Math.max(1, ...months.map((m) => m.n));
  const chosen = held ? [Math.min(...held), Math.max(...held)] : f.from === null && f.to === null ? null : [f.from ?? years[0], f.to ?? years[1]];
  const at = (x: number) => { const r = box.current!.getBoundingClientRect(); return all[Math.min(all.length - 1, Math.max(0, Math.floor(((x - r.left) / r.width) * all.length)))]!; };
  const pick = (a: number, b: number) => { const lo = Math.min(a, b), hi = Math.max(a, b); go((lo === hi && f.from === lo && f.to === lo) || (lo === years[0] && hi === years[1]) ? { from: null, to: null } : { from: lo, to: hi }); };
  const down = (e: PointerEvent) => { if (e.button !== 0) return; box.current!.setPointerCapture(e.pointerId); const y = at(e.clientX); setHeld([y, y]); };
  return (
    <div ref={box} role="group" aria-label="Year of second printing. Hold shift to choose several." className="column my-block flex cursor-ew-resize touch-pan-y select-none"
      onPointerDown={down} onPointerMove={(e) => { if (held) setHeld([held[0], at(e.clientX)]); }} onPointerUp={() => { if (held) pick(...held); setHeld(null); }} onPointerCancel={() => setHeld(null)}>
      {all.map((y) => {
        const on = !chosen || (y >= chosen[0]! && y <= chosen[1]!), line = Array.from({ length: 12 }, (_, i) => count.get(`${y}-${String(i + 1).padStart(2, "0")}`) ?? 0), n = line.reduce((a, b) => a + b, 0);
        return (
          <button key={y} type="button" aria-pressed={!!chosen && on} aria-label={`${y}, ${num(n)} plates`} onClick={(e) => { if (e.detail === 0) pick(y, e.shiftKey && f.from !== null ? f.from : y); }}
            className={`data group min-w-0 flex-1 cursor-[inherit] ${chosen && on ? "text-link" : on ? "" : "text-line"}`}>
            <span aria-hidden="true" className="block text-small opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100">{num(n)}</span>
            <svg viewBox="0 0 12 100" preserveAspectRatio="none" aria-hidden="true" className="block h-24 w-full overflow-visible sm:h-28">
              {line.map((v, i) => v > 0 && <path key={i} d={`M${i + 0.5} 100V${100 - (v / top) * 100}`} stroke="currentColor" strokeWidth={chosen && on ? 2 : 1.25} vectorEffect="non-scaling-stroke" />)}
              <path d="M0 100H12M0 100V108" stroke="var(--color-ink)" strokeWidth="1" vectorEffect="non-scaling-stroke" fill="none" />
            </svg>
            <span aria-hidden="true" className="block pt-2 text-small"><span className="hidden sm:inline">{y}</span><span className="sm:hidden">’{String(y).slice(2)}</span></span>
          </button>);
      })}
    </div>
  );
}
