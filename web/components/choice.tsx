"use client";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { num } from "@/lib/words";

export interface Option { value: string; text: string; n?: number }
interface Props { label: string; value: string; text: string; options: Option[] | null; changed: boolean; onOpen?: () => void; onPick: (v: string) => void; tail?: string }

/** A word in the filter sentence. It opens a list: a sheet from the bottom on a phone, a panel under the word elsewhere. */
export function Choice({ label, value, text, options, changed, onOpen, onPick, tail }: Props) {
  const word = useRef<HTMLButtonElement>(null), box = useRef<HTMLDialogElement>(null), list = useRef<HTMLUListElement>(null);
  const [open, setOpen] = useState(false), [q, setQ] = useState(""), [at, setAt] = useState<CSSProperties>({});
  const long = !options || options.length > 12, words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const found = (options ?? []).filter((o) => words.every((w) => o.text.toLowerCase().includes(w)));

  const show = () => {
    const r = word.current!.getBoundingClientRect(), w = 352, below = innerHeight - r.bottom, up = below < 300 && r.top > below;
    setAt({
      "--x": `${Math.max(12, Math.min(innerWidth - w - 12, r.left + r.width / 2 - w / 2))}px`,
      "--top": up ? "auto" : `${r.bottom + 8}px`, "--bottom": up ? `${innerHeight - r.top + 8}px` : "auto",
      "--room": `${Math.min(440, (up ? r.top : below) - 24)}px`,
    } as CSSProperties);
    setQ("");
    setOpen(true);
    onOpen?.();
  };
  useEffect(() => {
    if (!open) return;
    box.current?.showModal();
    box.current?.focus(); // not "Close", which would open with a ring around it
    list.current?.querySelector<HTMLElement>("[aria-current]")?.scrollIntoView({ block: "center" });
    const page = document.documentElement.style, before = page.overflow;
    page.overflow = "hidden";
    return () => { page.overflow = before; };
  }, [open]);
  const pick = (v: string) => { box.current?.close(); if (v !== value) onPick(v); };

  return <>
    <span className="whitespace-nowrap"><button ref={word} type="button" aria-haspopup="dialog" aria-label={`${label}: ${text}`} onClick={show} className={`word whitespace-normal ${changed ? "set" : ""}`}>{text}</button>{tail && <span className="tail">{tail}</span>}</span>
    {open && <dialog ref={box} tabIndex={-1} aria-label={label} style={at} className="sheet text-left text-base outline-none" onClose={() => setOpen(false)} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
      <div className="flex max-h-[inherit] flex-col">
        <div className="flex items-center justify-between border-b border-line pr-2 pl-5">
          <p className="py-tight">{label}</p>
          <button type="button" className="link min-h-11 px-3" onClick={() => box.current?.close()}>Close</button>
        </div>
        {long && <input type="search" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") e.preventDefault(); }} aria-label={`Find in ${label.toLowerCase()}`} placeholder="Find" className="min-h-12 shrink-0 border-b border-line bg-transparent px-5 outline-none placeholder:text-mute" />}
        <ul ref={list} className="overflow-y-auto overscroll-contain py-1">
          {found.map((o) => (
            <li key={o.value}><button type="button" aria-current={o.value === value ? "true" : undefined} onClick={() => pick(o.value)} className="flex min-h-12 w-full items-center gap-4 px-5 py-2 text-left leading-tight hover:bg-field aria-[current]:font-bold sm:min-h-10">
              <span className="flex-1">{o.text}</span>{o.n !== undefined && <span className="data font-normal text-mute">{num(o.n)}</span>}
            </button></li>))}
          {!options && <li className="px-5 py-tight text-mute">Loading</li>}
          {options && !found.length && <li className="px-5 py-tight text-mute">Nothing by that name</li>}
        </ul>
      </div>
    </dialog>}
  </>;
}
