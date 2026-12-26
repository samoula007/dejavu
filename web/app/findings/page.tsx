import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { FindingsFilters } from "@/components/filters";
import { Wall } from "@/components/cards";
import { findMatches, options, type Row } from "@/lib/db";
import { EMPTY, href, PAGE_SIZE, parseFilters, toQuery, type Filters, type RawParams } from "@/lib/filters";
import { PART, partAt, partTitle } from "@/lib/parts";
import type { Status } from "@/lib/types";
import { gap, num, plural } from "@/lib/words";

export const metadata: Metadata = { title: "Plates", description: "Every flagged pair of images, searchable by title, author, journal, DOI and PMCID.", alternates: { canonical: "/findings" } };

export default async function Findings({ searchParams }: { searchParams: Promise<RawParams> }) {
  const f = parseFilters(await searchParams), [r, opts] = await Promise.all([findMatches(f), options()]);
  if (f.page > r.pages) redirect(href({ ...f, page: r.pages }));
  const active = (["q", "journal", "country", "authors", "group", "article", "kind", "judge"] as const).filter((k) => f[k] !== "").length + (["cat", "tier", "status", "change"] as const).filter((k) => f[k].length).length + (["from", "to", "min", "max"] as const).filter((k) => f[k] !== null).length;
  const first = (f.page - 1) * PAGE_SIZE[f.view] + 1, list = toQuery({ ...f, page: 1 });
  const to = (row: Row, i: number) => `/match/${row.id}?${new URLSearchParams({ list, n: String(first + i) })}`;
  const sorted = Object.keys(r.facets.cat).some((p) => p !== "none"), one = f.cat.length === 1 ? f.cat[0]! : null;
  const view = "link flex min-h-11 items-center aria-[current]:text-ink aria-[current]:underline";
  return (
    <div className="wrap">
      <h1 className="title">{one ? partTitle(one) : "Plates"}</h1>
      {one && <p className="column -mt-tight pb-block text-center text-mute">{PART[one].means}</p>}
      <FindingsFilters f={f} facets={r.facets} months={r.months} countries={opts.countries} years={opts.years} active={active} sorted={sorted}>
        <div className="flex flex-wrap items-center justify-between gap-x-block pb-block">
          <p className="data" aria-live="polite">{plural(r.total, "plate")}{r.total > 0 && reviewed(r.facets.status, r.total, f.status.length > 0)}</p>
          <div className="flex flex-wrap items-center gap-x-5">
            <nav aria-label="View" className="flex gap-x-5">{(["gallery", "table"] as const).map((v) => <Link key={v} prefetch={false} scroll={false} href={href({ ...f, view: v, page: 1 })} aria-current={f.view === v ? "true" : undefined} className={view}>{v === "gallery" ? "Images" : "Table"}</Link>)}</nav>
            {r.total > 0 && <a className="link flex min-h-11 items-center" href={`/findings/export.csv${list ? `?${list}` : ""}`} download>CSV</a>}
          </div>
        </div>
        {f.article && <p className="pb-block text-center">These involve <Link className="link" href={`/article/${f.article}`}>{f.article}</Link>. <Link className="link" href={href({ ...f, article: "", page: 1 })}>Show all articles</Link></p>}
        {r.total === 0 ? <p className="column py-block text-center">Nothing fits this combination. Loosening the years or the months apart usually brings something back, or you can <Link className="link" href={href({ ...EMPTY, view: f.view })}>clear every filter</Link>.</p>
          : f.view === "gallery" ? <Wall rows={r.rows} to={to} parts={sorted && !one && f.sort === "part"} named={!one && f.sort !== "part"} /> : <Table rows={r.rows} to={to} sorted={sorted} />}
        {r.pages > 1 && <Pages f={f} pages={r.pages} />}
      </FindingsFilters>
    </div>
  );
}

/** Says how far review has got in this selection, unless a status filter already answers that. */
function reviewed(s: Partial<Record<Status, number>>, total: number, filtered: boolean) {
  const done = (s.confirmed ?? 0) + (s.false_positive ?? 0);
  return filtered ? "" : done ? `, ${num(done)} of ${num(total)} reviewed` : "";
}

function Table({ rows, to, sorted }: { sorted: boolean; rows: Row[]; to: (r: Row, i: number) => string }) {
  const th = "border-b border-ink py-2 pr-4 text-left whitespace-nowrap", td = "border-b border-line py-2.5 pr-4 align-top";
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Matches, scrolls sideways">
      <table className="w-full min-w-[52rem] text-small">
        <thead><tr>{["Plate", "Earlier article", "Later article", ...(sorted ? ["Category", "Classified"] : []), "Apart", "Shared authors", "Landmarks"].map((h) => <th key={h} scope="col" className={th}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => (
          <tr key={r.id}>
            <th scope="row" className={`${td} data text-left font-normal whitespace-nowrap`}><Link prefetch={false} className="link" href={to(r, i)}>{num(r.no)}</Link></th>
            {([["earlier", r.e_title, r.e_journal, r.e_date], ["later", r.l_title, r.l_journal, r.l_date]] as const).map(([s, t, j, d]) => <td key={s} className={`${td} w-1/3`}><span className="line-clamp-2">{t}</span><span className="text-mute"><span className="data">{d.slice(0, 4)}</span> {j}</span></td>)}
            {sorted && <><td className={td}>{PART[partAt(r.part)].name}</td><td className={`${td} whitespace-nowrap`}>{r.judge && { human: "By hand", astra: "By Astra", both: "By both" }[r.judge]}</td></>}
            <td className={`${td} whitespace-nowrap`}>{gap(r.months).replace(" apart", "")}</td><td className={`${td} data`}>{r.n_shared ?? "Unknown"}</td><td className={`${td} data`}>{num(r.keypoints)}</td>
          </tr>))}</tbody>
      </table>
    </div>
  );
}

function Pages({ f, pages }: { f: Filters; pages: number }) {
  const near = [...new Set([1, f.page - 1, f.page, f.page + 1, pages])].filter((p) => p >= 1 && p <= pages).sort((a, b) => a - b);
  const box = "data flex min-h-11 min-w-11 items-center justify-center px-3";
  const go = (p: number, text: string) => (p < 1 || p > pages ? <span className={`${box} text-mute`}>{text}</span> : <Link prefetch={false} className={`${box} link`} href={href({ ...f, page: p })}>{text}</Link>);
  return (
    <nav aria-label="Pages" className="mt-section flex flex-wrap items-center justify-center gap-1">
      {go(f.page - 1, "Previous")}
      {near.map((p, i) => <span key={p} className="hidden items-center sm:flex">{i > 0 && p - near[i - 1]! > 1 && <span className="px-1 text-mute">…</span>}{p === f.page ? <span aria-current="page" className={`${box}`}>{p}</span> : <Link prefetch={false} className={`${box} link`} href={href({ ...f, page: p })} aria-label={`Page ${p}`}>{num(p)}</Link>}</span>)}
      <span className="data px-3 text-small sm:hidden">Page {f.page} of {num(pages)}</span>
      {go(f.page + 1, "Next")}
    </nav>
  );
}
