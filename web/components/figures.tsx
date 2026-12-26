"use client";
import { useEffect, useRef, useState, ViewTransition, type ReactNode } from "react";
import type { ImportedMatch } from "@/lib/types";
import { imgUrl, WITHHELD } from "@/lib/words";

const SIDES = ["earlier", "later"] as const;
type Which = (typeof SIDES)[number];
interface Box { x: number; y: number; w: number; h: number }

/** The opening of a plate with its button, then both captions, both images and both sources on one grid. */
export function Figures({ m, title, text, above, below }: { m: Pick<ImportedMatch, "id" | "earlier" | "later" | "points">; title: ReactNode; text: ReactNode; above: Record<Which, ReactNode>; below: Record<Which, ReactNode> }) {
  const all = useRef<HTMLDivElement>(null), [boxes, setBoxes] = useState<Box[]>([]), [on, setOn] = useState(false);
  useEffect(() => {
    const el = all.current;
    if (!el) return;
    const read = () => { const o = el.getBoundingClientRect(); setBoxes([...el.querySelectorAll<HTMLElement>("[data-image]")].map((i) => { const r = i.getBoundingClientRect(); return { x: r.left - o.left, y: r.top - o.top, w: r.width, h: r.height }; })); };
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const [p, q] = boxes, row = p && q && q.x > p.x + p.w / 2;
  return <>
    <div className="grid gap-block py-block md:grid-cols-2">
      <div className="flex flex-col items-start justify-between gap-block">{title}{m.points.length > 0 && <button type="button" className="btn" aria-pressed={on} onClick={() => setOn(!on)}>Compare</button>}</div>
      <div className="space-y-tight">{text}</div>
    </div>
    <div ref={all} className="relative grid gap-x-block gap-y-tight md:grid-flow-col md:grid-cols-2 md:grid-rows-[auto_auto_auto]">
      {SIDES.flatMap((side) => { const i = m[side].img; return [
        <div key={`${side}1`} className={side === "later" ? "mt-block md:mt-0" : ""}>{above[side]}</div>,
        !i.key ? <div key={`${side}2`} className="flex items-center justify-center self-start bg-panel p-2 text-center text-mute" style={{ aspectRatio: `${i.w} / ${i.h}`, width: `min(100%, ${(75 * i.w) / i.h}svh)` }}>{WITHHELD}</div> :
        <div key={`${side}2`} data-image={side} className="self-start" style={{ aspectRatio: `${i.w} / ${i.h}`, width: `min(100%, ${(75 * i.w) / i.h}svh)` }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <ViewTransition name={`${m.id}-${side === "earlier" ? 1 : 2}`} share="morph" default="none"><img src={imgUrl(i.key)} alt={side === "earlier" ? "The earlier image" : "The later image"} width={i.w} height={i.h} fetchPriority="high" className="block h-full w-full" /></ViewTransition>
        </div>,
        <div key={`${side}3`}>{below[side]}</div>,
      ]; })}
        {on && p && q && <svg aria-hidden="true" data-testid="features" className="pointer-events-none absolute inset-0 h-full w-full overflow-visible">
          {m.points.map(([xa, ya, xb, yb], i) => {
            const x1 = p.x + xa * p.w, y1 = p.y + ya * p.h, x2 = q.x + xb * q.w, y2 = q.y + yb * q.h;
            return (
              <g key={i} stroke={`hsl(${(i * 137.5) % 360} 90% 68%)`} fill="none">
                {row && <path d={`M${x1} ${y1}L${x2} ${y2}`} strokeWidth="1" opacity=".75" />}
                <circle cx={x1} cy={y1} r="4.5" strokeWidth="2" /><circle cx={x2} cy={y2} r="4.5" strokeWidth="2" />
              </g>);
          })}
        </svg>}
    </div>
  </>;
}
