import type { Metadata } from "next";
import Link from "next/link";
import { journalIndex, kindIndex, options } from "@/lib/db";
import { href } from "@/lib/filters";
import { KINDS } from "@/lib/parts";
import { num } from "@/lib/words";
export const metadata: Metadata = { title: "Index", description: "Every journal and country with a plate here." };

/** Filed as in a printed index: "The Lancet" under L. */
const filed = (name: string) => name.replace(/^(the) (.+)$/i, "$2");
const letter = (name: string) => { const c = name.normalize("NFD").replace(/[^\p{L}\p{N}]/gu, "").charAt(0).toUpperCase(); return /[A-Z]/.test(c) ? c : "0–9"; };

export default async function IndexPage() {
  const [list, { countries }, kinds] = await Promise.all([journalIndex(), options(), kindIndex()]), by = new Map<string, { name: string; label: string; n: number }[]>();
  for (const j of list.map((x) => ({ ...x, label: filed(x.name) })).sort((a, b) => a.label.localeCompare(b.label, "en"))) by.set(letter(j.label), [...(by.get(letter(j.label)) ?? []), j]);
  const row = (key: string, label: string, n: number, to: string) => <li key={key}><Link prefetch={false} href={to} className="data flex min-h-10 items-end sm:min-h-8 group"><span className="max-w-[85%] group-hover:underline">{label}</span><span className="leader" /><span className="text-link">{num(n)}</span></Link></li>;
  const cols = "columns-1 gap-x-block sm:columns-2 xl:columns-3";
  return (
    <div className="wrap">
      <h1 className="title">Index</h1>
      <nav aria-label="Letters" className="sticky top-0 z-10 sm:top-16 mb-block -mx-[var(--gutter)] flex overflow-x-auto bg-paper px-[var(--gutter)] py-1 sm:mx-0 sm:flex-wrap sm:justify-center sm:px-0">{[...by.keys()].map((l) => <a key={l} href={`#${l}`} className="flex min-h-11 min-w-9 shrink-0 items-center justify-center text-link hover:underline">{l}</a>)}<a href="#countries" className="flex min-h-11 shrink-0 items-center px-2 text-link hover:underline">Countries</a><a href="#kinds" className="flex min-h-11 shrink-0 items-center px-2 text-link hover:underline">Pictures</a></nav>
      <div className={cols}>{[...by].map(([l, js]) => <section key={l} id={l} className="mb-block scroll-mt-36"><h2 className="break-after-avoid text-large">{l}</h2><ol>{js.map((j) => row(j.name, j.label, j.n, href({ journal: j.name })))}</ol></section>)}</div>
      <h2 id="countries" className="heading mt-section mb-block scroll-mt-36">Countries</h2>
      <ol className={cols}>{countries.map((c) => row(c.name, c.name, c.n, href({ country: c.name })))}</ol>
      <h2 id="kinds" className="heading mt-section mb-block scroll-mt-36">Kinds of picture</h2>
      <ol className={cols}>{kinds.map((k) => row(k.kind, KINDS[k.kind][0]!.toUpperCase() + KINDS[k.kind].slice(1), k.n, href({ kind: k.kind })))}</ol>
    </div>
  );
}
