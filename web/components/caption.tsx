"use client";
import { useEffect, useRef, useState } from "react";
/** A caption as printed. Long ones show three lines, so both images start at the same height. */
export function Caption({ text }: { text: string }) {
  const box = useRef<HTMLParagraphElement>(null), [open, setOpen] = useState(false), [long, setLong] = useState(false);
  useEffect(() => {
    const el = box.current;
    if (!el || open) return;
    const read = () => setLong(el.scrollHeight > el.clientHeight + 2);
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, [open]);
  return <div><p ref={box} className={open ? "" : "line-clamp-3"}>“{text}”</p>{(long || open) && <button type="button" className="link" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "less" : "more"}</button>}</div>;
}
