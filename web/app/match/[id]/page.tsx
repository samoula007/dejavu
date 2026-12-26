import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Match } from "@/components/plates";
import { ArrowKeys } from "@/components/arrow-keys";
import { getMatch, neighbours } from "@/lib/db";
import { EMPTY, parseFilters, toQuery } from "@/lib/filters";
import { cite } from "@/lib/prose";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | string[] | undefined>> };
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params, r = await getMatch(id);
  if (!r) return { title: "Match not found" };
  return { title: `Plate ${r.no.toLocaleString("en-US")}`, description: `One image in ${cite(r.earlier.journal, r.earlier.date)} and one in ${cite(r.later.journal, r.later.date)}.`, alternates: { canonical: `/match/${id}` } };
}
export default async function MatchPage({ params, searchParams }: Props) {
  const [{ id }, sp] = await Promise.all([params, searchParams]), r = await getMatch(id);
  if (!r) notFound();
  // From a filtered list the neighbours follow that list, otherwise all plates in their usual order.
  const list = typeof sp.list === "string" ? sp.list : "", f = parseFilters(Object.fromEntries(new URLSearchParams(list))), given = Number(sp.n);
  let n = Number.isInteger(given) && given > 0 ? given : 0, near = n ? await neighbours(f, n) : null, filter = toQuery(f);
  if (near?.current !== id) { filter = ""; n = r.at; near = await neighbours(EMPTY, n); }
  const step = (to: string, at: number) => (filter ? `/match/${to}?${new URLSearchParams({ list: filter, n: String(at) })}` : `/match/${to}`), c = "flex h-11 w-11 items-center justify-center text-link";
  const nav = (
    <nav aria-label="Plates" className="mt-section flex justify-center gap-4">
      {near.previous ? <Link rel="prev" aria-label="Previous plate" className={c} href={step(near.previous, n - 1)}><svg width="13" height="24" viewBox="0 0 13 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.75"><path d="M12 1L1.5 12 12 23" /></svg></Link> : <span />}
      {near.next && <Link rel="next" aria-label="Next plate" className={c} href={step(near.next, n + 1)}><svg width="13" height="24" viewBox="0 0 13 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.75"><path d="M1 1l10.5 11L1 23" /></svg></Link>}<ArrowKeys />
    </nav>
  );
  return <Match r={r} id={id} nav={nav} />;
}
