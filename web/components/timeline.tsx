"use client";
import Link from "next/link";
import { useRef, useState, type KeyboardEvent } from "react";
import { imgUrl } from "@/lib/words";

export interface Fig { img: string; w: number; h: number; year: number; journal: string; title: string }
export interface PlateData { id: string; no: number; earlier: Fig; later: Fig }

/** One plate per year. Choosing it brings its twin out from the year where it was printed again. */
export function Timeline({ plates, years, open }: { plates: PlateData[]; years: number[]; open: number }) {
  const [n, setN] = useState(open), p = plates[n], tabs = useRef<(HTMLButtonElement | null)[]>([]);
  if (!p) return null;
  const x = (y: number) => ((years.indexOf(y) + 0.5) / years.length) * 100, by = new Map(plates.map((q, i) => [q.earlier.year, i]));
  const key = (e: KeyboardEvent) => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { e.preventDefault(); const k = (n + d + plates.length) % plates.length; setN(k); tabs.current[k]?.focus(); } };
  const ratio = (f: Fig) => Math.min(2.6, Math.max(0.5, f.w / f.h));
  const fig = (f: Fig, no: number, cls = "") => (
    <figure key={`${p.id}${no}`} className={`relative min-w-0 ${cls}`} style={{ flex: `${ratio(f)} 1 0` }}>
      <div className="engraved bg-panel">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={imgUrl(f.img)} alt="" width={f.w} height={f.h} className="block w-full object-contain" style={{ aspectRatio: ratio(f) }} />
      </div>
      <figcaption className="mt-tight text-small">Fig. {no}. {f.title} <i>{f.journal}</i>, {f.year}.</figcaption>
    </figure>
  );
  return (
    <div>
      <div className="-mx-[var(--gutter)] overflow-x-auto px-[var(--gutter)]">
        <div className="relative min-w-[52rem]">
          <div role="tablist" aria-label="Plates by year" className="grid items-end" style={{ gridTemplateColumns: `repeat(${years.length}, minmax(0, 1fr))` }} onKeyDown={key}>
            {years.map((y) => { const i = by.get(y), q = i === undefined ? null : plates[i]!; return (
              <div key={y} className="px-1 text-center">
                {q && <button ref={(el) => { tabs.current[i!] = el; }} type="button" role="tab" id={`tab${i}`} aria-controls="plate" aria-selected={i === n} tabIndex={i === n ? 0 : -1} aria-label={`${y}: ${q.earlier.title}`} onClick={() => setN(i!)} className="block w-full pb-2">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={imgUrl(q.earlier.img, "thumb")} alt="" width={120} height={Math.round((120 * q.earlier.h) / q.earlier.w)} loading="lazy" className={`mx-auto max-h-24 w-auto max-w-full ${i === n ? "outline-2 outline-offset-2 outline-ink" : "opacity-75 hover:opacity-100"}`} />
                </button>}
              </div>); })}
          </div>
          <svg className="block h-5 w-full overflow-visible" preserveAspectRatio="none" viewBox="0 0 100 10" aria-hidden="true"><path d="M0 9.5H100" stroke="var(--color-mute)" vectorEffect="non-scaling-stroke" /><path d={`M${x(p.earlier.year)} 0V9.5H${x(p.later.year)}V0`} fill="none" stroke="var(--color-ink)" strokeWidth="2" vectorEffect="non-scaling-stroke" /></svg>
          <div className="data grid text-center text-small" style={{ gridTemplateColumns: `repeat(${years.length}, minmax(0, 1fr))` }}>{years.map((y) => <span key={y} className={y === p.later.year || y === p.earlier.year ? "" : "text-mute"}>{y}</span>)}</div>
        </div>
      </div>
      <div id="plate" role="tabpanel" aria-labelledby={`tab${n}`} className="mt-block overflow-clip">
        <div className="mx-auto flex flex-col gap-block p-2 sm:flex-row" style={{ maxWidth: `calc(54svh * ${ratio(p.earlier) + ratio(p.later)} + 3rem)` }}>{fig(p.earlier, 1, "z-10")}{fig(p.later, 2, "twin")}</div>
        <p className="mt-tight text-center"><Link href={`/match/${p.id}`} className="link inline-flex min-h-11 items-center">Plate {p.no.toLocaleString("en-US")}</Link></p>
      </div>
    </div>
  );
}
