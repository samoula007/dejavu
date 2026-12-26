import { ViewTransition } from "react";
import Link from "next/link";
import type { Row } from "@/lib/db";
import { href } from "@/lib/filters";
import { PART, partAt, partTitle } from "@/lib/parts";
import { imgUrl, STATUS, WITHHELD } from "@/lib/words";

type Props = { r: Row; to: string; named: boolean };
const thumb = (r: Row, side: "e" | "l", cls: string) => {
  if (!r[`${side}_img`]) return <span className="flex h-full w-full items-center justify-center bg-panel p-2 text-center text-small text-mute">{side === "e" && WITHHELD[r.withheld ?? "privacy"].replace(" The article is linked below.", "")}</span>;
  const ratio = r[`${side}_ratio`], w = ratio >= 1 ? 360 : Math.round(360 * ratio), h = ratio >= 1 ? Math.round(360 / ratio) : 360;
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={imgUrl(r[`${side}_img`], "thumb")} alt="" loading="lazy" decoding="async" width={w} height={h} className={cls} />;
};
const year = (d: string) => d.slice(0, 4);
const verdict = (r: Row) => (r.status === "unreviewed" ? null : <span className="block">{STATUS[r.status].name}</span>);
const label = (r: Row) => `${r.e_title} (${r.e_journal}, ${year(r.e_date)}) and ${r.l_title} (${r.l_journal}, ${year(r.l_date)})`;

/** A plate with its two figures, as wide as the figures need. */
function Plate({ r, to, named }: Props) {
  const c = (x: number) => Math.min(2.4, Math.max(0.55, x)), e = c(r.e_ratio), l = c(r.l_ratio);
  return (
    <article className="min-w-0" style={{ flex: `${e + l} 1 ${(e + l) * 7.5}rem` }}>
      <Link href={to} prefetch={false} className="group block"><span className="sr-only">{label(r)}</span>
        <span className="grid gap-1.5" style={{ gridTemplateColumns: `${e}fr ${l}fr` }}>
          <span className="block" style={{ aspectRatio: e }}><ViewTransition name={`${r.id}-1`} share="morph" default="none">{thumb(r, "e", "h-full w-full object-contain")}</ViewTransition></span><span className="block" style={{ aspectRatio: l }}><ViewTransition name={`${r.id}-2`} share="morph" default="none">{thumb(r, "l", "h-full w-full object-contain")}</ViewTransition></span>
        </span>
        <span className="mt-tight block text-small"><i>{r.e_journal}</i>, {year(r.e_date)}; <i>{r.l_journal}</i>, {year(r.l_date)}.{verdict(r)}</span>
      </Link>
      {named && partAt(r.part) !== "none" && <Link href={href({ cat: [partAt(r.part)] })} prefetch={false} className="link text-small">{PART[partAt(r.part)].name}</Link>}
    </article>
  );
}

/** `parts` breaks the wall up under the headings of the atlas; otherwise `named` puts each plate's part in its caption. */
export function Wall({ rows, to, parts = false, named = false }: { rows: Row[]; to: (r: Row, i: number) => string; parts?: boolean; named?: boolean }) {
  const runs: { part: number; from: number; rows: Row[] }[] = [];
  rows.forEach((r, i) => { const last = runs.at(-1); if (last && (!parts || last.part === r.part)) last.rows.push(r); else runs.push({ part: r.part, from: i, rows: [r] }); });
  return <>{runs.map((g) => (
    <section key={g.from} className={g.from ? "mt-section" : ""}>
      {parts && partAt(g.part) !== "none" && <><h2 className="heading">{partTitle(partAt(g.part))}</h2><p className="column mt-tight mb-block text-center text-mute">{PART[partAt(g.part)].means}</p></>}
      <div className="flex flex-wrap gap-block">{g.rows.map((r, i) => <Plate key={r.id} r={r} to={to(r, g.from + i)} named={named} />)}<span style={{ flex: "1000 1 0" }} /></div>
    </section>
  ))}</>;
}
