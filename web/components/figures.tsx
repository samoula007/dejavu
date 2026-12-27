"use client";
import { useCallback, useEffect, useId, useRef, useState, ViewTransition, type KeyboardEvent, type MouseEvent, type PointerEvent, type ReactNode, type RefObject } from "react";
import type { ImportedMatch } from "@/lib/types";
import { imgUrl, num, WITHHELD } from "@/lib/words";
import { clamp, HOME, MAX_ZOOM, project, zoomAt, type View } from "@/lib/zoom";
import { InkFilters, Inks } from "./inks";

const SIDES = ["earlier", "later"] as const;
type Which = (typeof SIDES)[number];
interface Box { x: number; y: number; w: number; h: number }
const MODES = [
  ["side", "Side by side", ""],
  ["inks", "Two inks", "FIRST is printed in blue and SECOND in orange, after evening out their brightness. Where they agree the two inks make grey."],
  ["overlay", "Overlay", ""],
  ["slider", "Slider", ""],
  ["blink", "Blink", ""],
] as const;
type Mode = (typeof MODES)[number][0];
/** When both articles carry the same date, or none that settles it, neither is called the earlier one. */
const names = (ordered: boolean) => (ordered ? { earlier: "Earlier", later: "Later", first: "the earlier image", second: "the later image" } : { earlier: "Image A", later: "Image B", first: "image A", second: "image B" });

type Slim = Pick<ImportedMatch, "id" | "withheld" | "orderKnown" | "earlier" | "later" | "points" | "moving" | "tone">;

/** The opening of a plate, then the viewer: captions, both images and both sources, with the ways to compare them. */
export function Figures({ m, title, text, above, below }: { m: Slim; title: ReactNode; text: ReactNode; above: Record<Which, ReactNode>; below: Record<Which, ReactNode> }) {
  const NAMES = names(m.orderKnown), of = { earlier: NAMES.first, later: NAMES.second }, upper = (t: string) => t[0]!.toUpperCase() + t.slice(1);
  const shown = !!(m.earlier.img.key && m.later.img.key), canAlign = shown && !!(m.earlier.aligned.key && m.later.aligned.key);
  const [mode, setMode] = useState<Mode>("side"), [view, setView] = useState<View>(HOME), [aligned, setAligned] = useState(false), [points, setPoints] = useState(false);
  const [mix, setMix] = useState(50), [split, setSplit] = useState(50), [front, setFront] = useState<Which>("earlier"), [playing, setPlaying] = useState(true);
  const stage = useRef<HTMLDivElement>(null), touches = useRef(new Map<number, { x: number; y: number }>()), id = useId();
  const side = mode === "side", lines = side && !aligned && points && m.points.length > 0;

  useEffect(() => { if (matchMedia("(prefers-reduced-motion: reduce)").matches) setPlaying(false); }, []);
  useEffect(() => {
    if (mode !== "blink" || !playing) return;
    const t = setInterval(() => setFront((f) => (f === "earlier" ? "later" : "earlier")), 800);
    return () => clearInterval(t);
  }, [mode, playing]);

  const paneAt = (x: number, y: number): DOMRect | null => {
    const all = [...(stage.current?.querySelectorAll<HTMLElement>("[data-pane]") ?? [])].map((e) => e.getBoundingClientRect());
    return all.find((r) => x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) ?? all[0] ?? null;
  };
  const zoomTo = useCallback((factor: number, x?: number, y?: number) => {
    const r = x === undefined || y === undefined ? null : paneAt(x, y);
    setView((v) => (r ? zoomAt(v, factor, (x! - r.left) / r.width - 0.5, (y! - r.top) / r.height - 0.5) : zoomAt(v, factor)));
  }, []);
  // Pinch on a trackpad arrives as ctrl+wheel. A plain wheel keeps scrolling the page.
  useEffect(() => {
    const el = stage.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => { if ((!e.ctrlKey && !e.metaKey) || !(e.target as HTMLElement).closest("[data-pane]")) return; e.preventDefault(); zoomTo(Math.exp(-e.deltaY * 0.01), e.clientX, e.clientY); };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, [zoomTo, side]);

  const onPane = (t: EventTarget) => { const el = t as HTMLElement; return !!el.closest("[data-pane]") && !el.closest("[data-handle]"); };
  const down = (e: PointerEvent<HTMLDivElement>) => {
    if (!onPane(e.target)) return;
    touches.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (view.z > 1 || touches.current.size > 1) e.currentTarget.setPointerCapture(e.pointerId);
  };
  const move = (e: PointerEvent<HTMLDivElement>) => {
    const was = touches.current.get(e.pointerId);
    if (!was) return;
    const other = [...touches.current].find(([k]) => k !== e.pointerId)?.[1], now = { x: e.clientX, y: e.clientY };
    touches.current.set(e.pointerId, now);
    if (other) {
      const d0 = Math.hypot(was.x - other.x, was.y - other.y), d1 = Math.hypot(now.x - other.x, now.y - other.y);
      if (d0 > 0) zoomTo(d1 / d0, (now.x + other.x) / 2, (now.y + other.y) / 2);
    } else {
      const r = paneAt(now.x, now.y);
      if (r) setView((v) => (v.z > 1 ? clamp({ z: v.z, x: v.x + (now.x - was.x) / r.width, y: v.y + (now.y - was.y) / r.height }) : v));
    }
  };
  const up = (e: PointerEvent<HTMLDivElement>) => { touches.current.delete(e.pointerId); };
  const key = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!(e.target as HTMLElement).hasAttribute("data-pane") || e.metaKey || e.ctrlKey || e.altKey) return;
    const s = 0.12, pan = (x: number, y: number) => setView((v) => clamp({ z: v.z, x: v.x + x, y: v.y + y }));
    const acts: Record<string, () => void> = { "+": () => zoomTo(1.5), "=": () => zoomTo(1.5), "-": () => zoomTo(1 / 1.5), "0": () => setView(HOME) };
    if (view.z > 1) Object.assign(acts, { ArrowLeft: () => pan(s, 0), ArrowRight: () => pan(-s, 0), ArrowUp: () => pan(0, s), ArrowDown: () => pan(0, -s) });
    const act = acts[e.key];
    if (act) { e.preventDefault(); act(); }
  };
  const handlers = { onPointerDown: down, onPointerMove: move, onPointerUp: up, onPointerCancel: up, onPointerLeave: up, onKeyDown: key, onDoubleClick: (e: MouseEvent<HTMLDivElement>) => { if (onPane(e.target)) zoomTo(2, e.clientX, e.clientY); } };

  const moved = { transform: `translate(${view.x * 100}%, ${view.y * 100}%) scale(${view.z})` };
  const paneStyle = { touchAction: view.z > 1 ? ("none" as const) : ("pan-y" as const), cursor: view.z > 1 ? "grab" : undefined };
  const img = (s: Which, which: "img" | "aligned") => {
    const i = m[s][which];
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={imgUrl(i.key)} alt={upper(of[s])} width={i.w} height={i.h} draggable={false} fetchPriority="high" className="absolute inset-0 block h-full w-full object-contain select-none" />;
  };
  const tag = (s: Which, right = false) => <span className={`pointer-events-none absolute top-0 z-10 bg-panel px-2 pb-0.5 text-small ${right ? "right-0" : "left-0"}`}>{NAMES[s]}</span>;
  const a = m.earlier.aligned, size = (w: number, h: number) => ({ aspectRatio: `${w} / ${h}`, width: `min(100%, ${(75 * w) / h}svh)` });
  const label = "Plus and minus zoom, arrow keys move, zero resets.";

  const tools = shown && (
    <div className="flex flex-wrap items-center justify-between gap-x-block gap-y-tight md:pt-tight">
      <div role="radiogroup" aria-label="How to compare the two images" className="grid w-full grid-cols-5 sm:flex sm:w-auto">
        {MODES.filter(([k]) => k === "side" || canAlign).map(([k, name]) => (
          <label key={k} className="relative flex">
            <input type="radio" name={`${id}mode`} value={k} checked={mode === k} onChange={() => { setMode(k); setView(HOME); }} className="peer absolute inset-0 cursor-pointer opacity-0" />
            <span className="flex min-h-11 w-full items-center justify-center border-y border-r border-ink bg-panel px-1 text-center text-small leading-tight [label:first-child>&]:border-l peer-checked:bg-ink peer-checked:text-on-ink peer-hover:not-peer-checked:bg-field peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ink sm:px-4">{name}</span>
          </label>
        ))}
      </div>
      <div className="hidden items-center sm:flex" role="group" aria-label="Zoom, both images together">
        <button type="button" className="btn w-11 px-0" aria-label="Zoom out" disabled={view.z <= 1} onClick={() => zoomTo(1 / 1.5)}>−</button>
        <button type="button" className="data min-h-11 w-16 border-y border-ink bg-panel text-center text-small" aria-label={`${Math.round(view.z * 100)}%, back to 100%`} disabled={view.z === 1} onClick={() => setView(HOME)}>{Math.round(view.z * 100)}%</button>
        <button type="button" className="btn w-11 px-0" aria-label="Zoom in" disabled={view.z >= MAX_ZOOM} onClick={() => zoomTo(1.5)}>+</button>
      </div>
    </div>
  );

  const after = shown && (
    <div className="flex min-h-11 flex-wrap items-center gap-x-block gap-y-1 text-small">
      {side && <>
        {canAlign && <Check on={aligned} set={(v) => { setAligned(v); if (v) setPoints(false); }}>Line them up</Check>}
        {m.points.length > 0 && <Check on={points && !aligned} set={(v) => { setPoints(v); if (v) setAligned(false); }}>Show {num(m.points.length)} landmarks</Check>}
      </>}
      {mode === "inks" && <p className="max-w-(--container-column) text-mute">{MODES[1][2].replace("FIRST", upper(NAMES.first)).replace("SECOND", NAMES.second)}</p>}
      {mode === "overlay" && <label className="flex w-full items-center gap-3 sm:w-96"><span>{NAMES.earlier}</span><input type="range" className="flex-1 accent-ink" min={0} max={100} value={mix} onChange={(e) => setMix(Number(e.target.value))} aria-label={`Fade from ${NAMES.first} to ${NAMES.second}`} /><span>{NAMES.later}</span></label>}
      {mode === "slider" && <p className="text-mute">Drag the line: {NAMES.first} on its left, {NAMES.second} on its right.</p>}
      {mode === "blink" && <div className="flex gap-2"><button type="button" className="btn min-w-24" onClick={() => setPlaying(!playing)}>{playing ? "Pause" : "Play"}</button><button type="button" className="btn" onClick={() => { setPlaying(false); setFront(front === "earlier" ? "later" : "earlier"); }}>Swap once</button></div>}
    </div>
  );

  // Phones read one column: the controls first, then each article in turn. Wider screens set the captions side by side,
  // the controls under them, then the images and the sources, so the buttons sit right above what they change.
  const at = { cap: ["md:col-start-1 md:row-start-1", "md:col-start-2 md:row-start-1"], pic: ["md:col-start-1 md:row-start-3", "md:col-start-2 md:row-start-3"], src: ["md:col-start-1 md:row-start-5", "md:col-start-2 md:row-start-5"] };
  return <>
    <div className="grid gap-block py-block md:grid-cols-2">
      <div>{title}</div>
      <div className="space-y-tight">{text}</div>
    </div>
    {mode === "inks" && <InkFilters />}
    <div ref={stage} {...handlers} className="relative grid gap-x-block gap-y-tight md:grid-cols-2">
      {tools && <div className="order-first md:order-none md:col-span-2 md:row-start-2">{tools}</div>}
      {after && <div className="order-first md:order-none md:col-span-2 md:row-start-4">{after}</div>}
      {SIDES.map((s, k) => <div key={`${s}1`} className={`${at.cap[k]} ${side && k === 1 ? "mt-block max-md:order-1 md:mt-0" : ""}`}>{above[s]}</div>)}
      {side ? SIDES.map((s, k) => { const i = m[s][aligned ? "aligned" : "img"]; return !m[s].img.key
        ? <div key={`${s}2`} className={`flex items-center justify-center self-start bg-panel p-2 text-center text-mute ${at.pic[k]} ${k === 0 ? "" : "max-md:order-1"}`} style={size(m[s].img.w, m[s].img.h)}>{WITHHELD[m.withheld ?? "privacy"]}</div>
        : <div key={`${s}2`} data-pane={s} tabIndex={0} role="group" aria-label={`${upper(of[s])}. ${label}`} className={`relative self-start overflow-hidden ${at.pic[k]} ${k === 0 ? "" : "max-md:order-1"}`} style={{ ...size(i.w, i.h), ...paneStyle }}>
            <div className="absolute inset-0" style={moved}>
              <ViewTransition name={`${m.id}-${s === "earlier" ? 1 : 2}`} share="morph" default="none">{img(s, aligned ? "aligned" : "img")}</ViewTransition>
            </div>
          </div>; })
      : <div className="md:col-span-2 md:row-start-3">
          <div data-pane="both" data-testid="stack" tabIndex={0} role="group" aria-label={`Both images in one frame. ${label}`} className="relative mx-auto overflow-hidden bg-panel" style={{ ...size(a.w, a.h), ...paneStyle }}>
            {mode === "inks" && <div className="absolute inset-0" style={moved}><Inks m={m} /></div>}
            {mode === "overlay" && <div className="absolute inset-0" style={moved}>{img("earlier", "aligned")}<div className="absolute inset-0" style={{ opacity: mix / 100 }}>{img("later", "aligned")}</div></div>}
            {mode === "blink" && <>
              <div className="absolute inset-0" style={moved}>{SIDES.map((s) => <div key={s} className="absolute inset-0" style={{ visibility: front === s ? "visible" : "hidden" }}>{img(s, "aligned")}</div>)}</div>
              {tag(front)}
            </>}
            {mode === "slider" && <>
              <div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}><div className="absolute inset-0" style={moved}>{img("earlier", "aligned")}</div></div>
              <div className="absolute inset-0" style={{ clipPath: `inset(0 0 0 ${split}%)` }}><div className="absolute inset-0" style={moved}>{img("later", "aligned")}</div></div>
              <Divider at={split} set={setSplit} />
              {tag("earlier")}{tag("later", true)}
            </>}
          </div>
        </div>}
      {SIDES.map((s, k) => <div key={`${s}3`} className={`${at.src[k]} ${side && k === 1 ? "max-md:order-1" : ""} ${!side ? "max-md:order-2" : ""}`}>{below[s]}</div>)}
      {lines && <Points m={m} view={view} stage={stage} />}
    </div>
  </>;
}

function Check({ on, set, children }: { on: boolean; set: (v: boolean) => void; children: ReactNode }) {
  return <label className="flex min-h-11 cursor-pointer items-center gap-2"><input type="checkbox" className="h-5 w-5 accent-ink" checked={on} onChange={(e) => set(e.target.checked)} />{children}</label>;
}

function Divider({ at, set }: { at: number; set: (v: number) => void }) {
  const drag = (e: PointerEvent<HTMLDivElement>) => { const r = e.currentTarget.parentElement?.getBoundingClientRect(); if (r) set(Math.min(100, Math.max(0, ((e.clientX - r.left) / r.width) * 100))); };
  return (
    <div data-handle role="slider" tabIndex={0} aria-label="Position of the dividing line" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(at)}
      onPointerDown={(e) => { e.stopPropagation(); e.currentTarget.setPointerCapture(e.pointerId); }} onPointerMove={(e) => { if (e.currentTarget.hasPointerCapture(e.pointerId)) { e.stopPropagation(); drag(e); } }}
      onKeyDown={(e) => { const d = ({ ArrowLeft: -2, ArrowDown: -2, ArrowRight: 2, ArrowUp: 2, Home: -100, End: 100 } as Record<string, number>)[e.key]; if (d) { e.preventDefault(); e.stopPropagation(); set(Math.min(100, Math.max(0, at + d))); } }}
      className="absolute top-0 bottom-0 z-10 w-11 -translate-x-1/2 cursor-ew-resize touch-none" style={{ left: `${at}%` }}>
      <span className="absolute inset-y-0 left-1/2 w-0.5 -translate-x-1/2 bg-ink" />
      <span className="absolute top-1/2 left-1/2 flex h-11 w-11 -translate-1/2 items-center justify-center border border-ink bg-panel text-ink"><svg width="20" height="12" viewBox="0 0 20 12" aria-hidden="true"><path d="M6 1L1 6l5 5M14 1l5 5-5 5" fill="none" stroke="currentColor" strokeWidth="2" /></svg></span>
    </div>
  );
}

function Points({ m, view, stage }: { m: Slim; view: View; stage: RefObject<HTMLDivElement | null> }) {
  const [panes, setPanes] = useState<Box[]>([]);
  useEffect(() => {
    const el = stage.current;
    if (!el) return;
    const read = () => { const o = el.getBoundingClientRect(); setPanes([...el.querySelectorAll<HTMLElement>("[data-pane]")].map((p) => { const r = p.getBoundingClientRect(); return { x: r.left - o.left, y: r.top - o.top, w: r.width, h: r.height }; })); };
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, [stage]);
  const [p, q] = panes;
  if (!p || !q) return null;
  const row = q.x > p.x + p.w / 2, inside = (x: number, y: number, r: Box) => x >= 0 && y >= 0 && x <= r.w && y <= r.h;
  return (
    <svg aria-hidden="true" className="pointer-events-none absolute inset-0 h-full w-full overflow-visible" data-testid="features">
      {m.points.map(([xa, ya, xb, yb], i) => {
        const [ax, ay] = project(view, p, m.earlier.img, xa, ya), [bx, by] = project(view, q, m.later.img, xb, yb);
        const okA = inside(ax, ay, p), okB = inside(bx, by, q);
        return (
          <g key={i} stroke={`hsl(${(i * 137.5) % 360} 90% 68%)`} fill="none">
            {row && okA && okB && <path d={`M${p.x + ax} ${p.y + ay}L${q.x + bx} ${q.y + by}`} strokeWidth="1" opacity=".75" />}
            {okA && <circle cx={p.x + ax} cy={p.y + ay} r="4.5" strokeWidth="2" />}
            {okB && <circle cx={q.x + bx} cy={q.y + by} r="4.5" strokeWidth="2" />}
          </g>
        );
      })}
    </svg>
  );
}
