import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";
import type { FullMatch, getOverview, Row } from "@/lib/db";
import { href } from "@/lib/filters";
import { JUDGES, PART, type Verdict } from "@/lib/parts";
import { cite, person } from "@/lib/prose";
import type { ImportedMatch } from "@/lib/types";
import { num } from "@/lib/words";
import { site } from "@/site.config";
import { Wall } from "./cards";
import { Caption } from "./caption";
import { Figures } from "./figures";
import { AuthorNames, Originals, slim } from "./match-parts";
import { Name } from "./nav";
import { Timeline, type PlateData } from "./timeline";

export function Home({ o, plates, rows }: { o: Awaited<ReturnType<typeof getOverview>>; plates: (Row & { json: string })[]; rows: Row[] }) {
  const data = plates.map((r): PlateData => {
    const m = JSON.parse(r.json) as ImportedMatch, fig = (s: "earlier" | "later") => ({ img: m[s].img.key, w: m[s].img.w, h: m[s].img.h, year: Number((s === "earlier" ? r.e_date : r.l_date).slice(0, 4)), journal: s === "earlier" ? r.e_journal : r.l_journal, title: (s === "earlier" ? r.e_title : r.l_title).replace(/\.?$/, ".") });
    return { id: r.id, no: r.no, earlier: fig("earlier"), later: fig("later") };
  });
  const seen = data.flatMap((p) => [p.earlier.year, p.later.year]), first = Math.min(...seen), years = Array.from({ length: data.length ? Math.max(...seen) - first + 1 : 0 }, (_, i) => first + i);
  return (
    <div className="wrap">
      <header className="py-block text-center">
        {/* --ems sets the size of the name: the width of the page divided by the font size. In Federo the name is 5.56 wide. */}
        <h1><span className="masthead block"><span className="name" style={{ "--ems": 7 } as CSSProperties}><Name /></span></span>
          <span className="mt-tight block text-[clamp(1.22rem,3.7vw,3.3rem)] leading-[1.12]">Clinical images printed in more than one case report</span></h1>
        <p className="mt-tight text-large">{num(o.review?.found ?? o.shown)} matches found among {num(o.study.articles)} articles</p>
      </header>
      {data.length > 0 && <Timeline plates={data} years={years} open={Math.max(0, data.findIndex((p) => p.earlier.year === 2015))} />}
      {o.classified > 0 && <nav aria-labelledby="parts" className="column mt-section">
        <h2 id="parts" className="heading">Contents</h2>
        <ol className="mt-block">{o.parts.filter((p) => p.part !== "none" && p.part !== "fal").map(({ part, n }) => (
          <li key={part}><Link prefetch={false} href={href({ cat: [part] })} className="group block py-tight">
            <span><span className="flex items-end text-large"><span className="group-hover:underline">{PART[part].name}</span><span className="leader" /><span className="data text-link">{num(n)}</span></span><span className="mt-1 block text-mute text-small">{PART[part].means}</span></span>
          </Link></li>))}</ol>
      </nav>}
      <div className="mt-section"><Wall named rows={rows} to={(r) => `/match/${r.id}`} /></div>
    </div>
  );
}

export function Match({ r, id, nav }: { r: FullMatch; id: string; nav: ReactNode }) {
  const { m, verdict: v } = r;
  // What the articles say about the source goes next to the category, where nobody can miss it.
  const which = (s: "earlier" | "later") => (m.orderKnown ? `the ${s} image` : s === "earlier" ? "image A" : "image B");
  const credits = [...(r.note ? [r.note] : []), ...(v?.category === "dis" && v.credit ? [v.credit] : []), ...(["earlier", "later"] as const).flatMap((s) => (m[s].credit ? [`Printed with ${which(s)}: “${m[s].credit}”`] : []))];
  const cut = m.withheld ? "" : m.earlier.aligned.key ? "Each image is a panel cut from the published figure and saved in a web format. In the aligned views one image is also turned and scaled; those views are under the same licences as the images." : "Each image is a panel of the published figure, saved in a web format and not otherwise changed. A licence here does not allow adaptations, so the images are only shown side by side.";
  return (
    <div className="wrap">
      <Figures key={id} m={slim(m)}
        title={<div><h1 className="data text-title">Plate {num(r.no)}</h1>{v && <p className="mt-tight flex flex-wrap items-center gap-x-4 gap-y-2 text-small text-mute"><Link className="link" href={href({ cat: [v.category] })}>{PART[v.category].name}</Link>{JUDGES[v.judge]}{v.judge === "astra" && ", not checked by a person"}</p>}
          {credits.map((c) => <p key={c} className="mt-tight">{c}</p>)}
          <p className="mt-tight text-small">This page compares what two articles have printed. It is not a finding of misconduct by anyone.</p></div>}
        text={v && <><p>{v.note || PART[v.category].means}</p>{v.credit && v.category !== "dis" && <p>{v.credit}</p>}{v.caveat && <p>{v.caveat}</p>}</>}
        above={{ earlier: m.earlier.caption && <Caption text={m.earlier.caption} />, later: m.later.caption && <Caption text={m.later.caption} /> }}
        below={{ earlier: <Source r={r} side="earlier" />, later: <Source r={r} side="later" /> }} />
      <p className="column mt-section text-center text-small text-mute">The page draws no conclusion about how the image came to be in both, or about the conduct of anyone named. Notes and categories are made with the help of AI and can contain errors. {cut} <a className="link" href={`${site.contact}?subject=${encodeURIComponent(`Plate ${r.no} (${id})`)}`}>Report an error or ask for removal</a>. <Link className="link" href="/corrections">How corrections work</Link></p>
      {nav}
    </div>
  );
}

interface Side { r: FullMatch; side: "earlier" | "later" }
/** Below it: where it was printed. */
function Source({ r, side }: Side) {
  const a = r[side];
  return (
    <div className="space-y-tight">
      <p><Link className="link" href={`/article/${a.id}`}>{a.title}</Link>. <i>{a.journal}</i>, {cite("", a.date).slice(2)}.</p>
      <div className="space-y-1 text-small text-mute"><p><AuthorNames a={a} shared={r.m.sharedAuthors} /></p><Originals a={a} /></div>
    </div>
  );
}
