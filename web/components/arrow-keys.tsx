"use client";
import { useEffect } from "react";
/** The left and right arrow keys follow the Previous and Next links, unless a control on the page has the focus. */
export function ArrowKeys() {
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const rel = { ArrowLeft: "prev", ArrowRight: "next" }[e.key], at = document.activeElement;
      if (!rel || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || (at && at !== document.body && at.id !== "main" && !at.matches("a[rel]"))) return;
      document.querySelector<HTMLAnchorElement>(`a[rel="${rel}"]`)?.click();
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, []);
  return null;
}
