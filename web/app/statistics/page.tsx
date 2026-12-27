import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { getOverview } from "@/lib/db";
import { href } from "@/lib/filters";
import { KINDS, PART } from "@/lib/parts";
import type { Rate, Spread } from "@/lib/statistics";
import { CHANGE, num, pct } from "@/lib/words";

export const metadata: Metadata = { title: "Statistics", description: "How often clinical images are printed again in case reports: by year, by kind, by journal, and after how long." };
const per = (x: number) => (x * 1000).toFixed(1), part = (x: number) => pct(x, 0), upper = (t: string) => t[0]!.toUpperCase() + t.slice(1);
const months = (x: number) => (x < 10 ? x.toFixed(1) : String(Math.round(x))), range = (s: Spread) => `${months(s.from)} to ${months(s.to)}`;

function Section({ title, children, text }: { title: string; text?: ReactNode; children: ReactNode }) {
  return <section className="column mt-section"><h2 className="heading">{title}</h2>{text && <p className="mt-block">{text}</p>}<div className="mt-block">{children}</div></section>;
}
/** A row of a table of contents: what, dots, how many. */
const Line = ({ text, value }: { text: string; value: string }) => <li className="data flex min-h-11 items-end"><span>{text}</span><span className="leader" /><span className="shrink-0">{value}</span></li>;
/** Label, bar, number. Bars share one scale that starts at zero. */
function Bars({ rows }: { rows: { name: string; n: number; share: number; to?: string }[] }) {
  const top = Math.max(...rows.map((r) => r.n));
  return <ol>{rows.map((r) => (
    <li key={r.name} className="data grid grid-cols-[8.5rem_1fr_6rem] items-center gap-x-4 py-1.5 text-small sm:grid-cols-[11rem_1fr_7rem]">
      {r.to ? <Link prefetch={false} className="link" href={r.to}>{r.name}</Link> : <span>{r.name}</span>}
      <span aria-hidden="true" className="block h-3"><span className="block h-full bg-ink" style={{ width: `${(r.n / top) * 100}%` }} /></span>
      <span className="text-right">{num(r.n)} <span className="text-mute">{part(r.share)}</span></span>
    </li>))}</ol>;
}
const ci = (r: Rate) => `${per(r.low)} to ${per(r.high)}`;

export default async function StatisticsPage() {
  const o = await getOverview(), s = o.statistics;
  if (!s) return <div className="wrap"><h1 className="title">Statistics</h1><p className="column text-center">The statistics are being prepared.</p></div>;
  const top = Math.max(...s.years.map((y) => y.high)), wide = Math.max(...s.journals.map((j) => j.high)), most = Math.max(...s.quarters), th = "border-b border-ink px-2 py-2 text-right align-bottom font-normal text-mute first:pl-0 first:text-left last:pr-0", td = "border-b border-line px-2 py-2.5 text-right first:pl-0 first:text-left last:pr-0";
  return (
    <div className="wrap">
      <h1 className="title">Statistics</h1>
      <div className="column">
        <ol>
          <Line text="Case reports that print an image again" value={`${per(s.overall.n / s.overall.of)} in 1,000`} />
          <Line text="Pairs of articles with an image in common" value={num(s.pairs)} />
          <Line text="Articles involved" value={num(s.articles)} />
          <Line text="Plates" value={num(s.plates)} />
          {s.interval && <Line text="Median time between the two articles" value={`${months(s.interval.median)} months`} />}
        </ol>
        <p className="mt-block text-small text-mute">The rate counts later articles, {num(s.overall.n)} of {num(s.overall.of)} case reports published from {s.since} to {s.until} (95% confidence interval {ci(s.overall)}). Each pair of articles counts once, however many images it shares.{!!o.review?.pending && ` ${num(o.review.pending)} plates that no person has checked are not published and not counted anywhere on this page, so the rates are lower than they would be with them.`}</p>
      </div>

      <Section title="By year" text={`Case reports that print an earlier image again, for every 1,000 published that year. The thin line is the 95% confidence interval.`}>
        <ol className="flex h-72 gap-1.5 sm:gap-4">{s.years.map((y) => (
          <li key={y.year} className="data flex min-w-0 flex-1 flex-col text-center text-small">
            <div className="relative flex-1 border-b border-ink">
              <span aria-hidden="true" className="absolute inset-x-[18%] bottom-0 bg-ink" style={{ height: `${(y.n / y.of / top) * 88}%` }} />
              <span aria-hidden="true" className="absolute left-1/2 w-px bg-mute" style={{ bottom: `${(y.low / top) * 88}%`, height: `${((y.high - y.low) / top) * 88}%` }} />
              <span className="absolute inset-x-0" style={{ bottom: `calc(${(y.high / top) * 88}% + .2rem)` }}>{per(y.n / y.of)}</span>
            </div>
            <Link prefetch={false} className="link pt-1.5" href={href({ from: y.year, to: y.year })} aria-label={`${y.year}: ${per(y.n / y.of)} in 1,000, ${num(y.n)} of ${num(y.of)}`}><span className="hidden sm:inline">{y.year}</span><span className="sm:hidden">’{String(y.year).slice(2)}</span></Link>
          </li>))}</ol>
      </Section>

      <Section title="By category">
        <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Table by category">
          <table className="data w-full min-w-[38rem] text-small">
            <thead><tr>{["Category", "Pairs", "Plates", "Months apart, median", "Middle half", "Shared authors", "Same journal"].map((h) => <th key={h} scope="col" className={th}>{h}</th>)}</tr></thead>
            <tbody>{s.parts.map((p) => <tr key={p.category}><th scope="row" className={`${td} font-normal`}><Link prefetch={false} className="link" href={href({ cat: [p.category] })}>{PART[p.category].name}</Link></th><td className={td}>{num(p.pairs)}</td><td className={td}>{num(p.plates)}</td><td className={td}>{p.interval && months(p.interval.median)}</td><td className={`${td} whitespace-nowrap`}>{p.interval && range(p.interval)}</td><td className={td}>{part(p.sharedAuthors)}</td><td className={td}>{part(p.sameJournal)}</td></tr>)}</tbody>
          </table>
        </div>
        <p className="mt-tight text-small text-mute">Two articles that share images of different kinds appear in more than one category.</p>
      </Section>

      <Section title="Time between the two articles" text={s.interval && `Half of the pairs are less than ${Math.round(s.interval.median)} months apart. Each bar is three months.`}>
        <div role="img" aria-label={`Pairs of articles by time apart, from ${s.quarters[0]} within three months to ${s.quarters.at(-1)} after nearly five years`}>
          <div className="flex h-56 items-end gap-0.5 border-b border-ink">{s.quarters.map((n, i) => <span key={i} title={`${i * 3} to ${i * 3 + 3} months: ${n} pairs`} className="data relative flex-1 bg-ink" style={{ height: `${(n / most) * 90}%` }}>{i === 0 && <span className="absolute bottom-full left-0 pb-0.5 text-small">{n}</span>}</span>)}</div>
          <div className="data mt-1.5 flex justify-between text-small"><span>0</span><span>1 year</span><span>2</span><span>3</span><span>4</span><span>5</span></div>
        </div>
      </Section>

      <Section title="Images in common" text="How many images the two articles of a pair share.">
        <Bars rows={["1 image", "2 to 4", "5 to 9", "10 or more"].map((name, i) => ({ name, n: s.pictures[i]!, share: s.pictures[i]! / s.pairs }))} />
      </Section>

      <Section title="Kinds of image" text={`The ${num(s.kindsKnown)} plates whose image can be named from the note or the caption.`}>
        <Bars rows={s.kinds.map((k) => ({ name: upper(KINDS[k.kind]), n: k.n, share: k.n / s.kindsKnown, to: href({ kind: k.kind }) }))} />
      </Section>

      <Section title="What differs in the second printing" text="In plates. One image can differ in several ways.">
        <Bars rows={s.changes.map((c) => ({ name: c.change === "none" ? "Nothing" : CHANGE[c.change], n: c.n, share: c.n / s.plates, to: href({ change: [c.change] }) }))} />
      </Section>

      <Section title="By journal" text={`Case reports that print an earlier image again, for every 1,000 the journal published since ${s.since}, with the 95% confidence interval. Journals with at least ${num(s.journalMinimum)} case reports and ${s.journalFound} such articles. The rate describes the articles this search found and says nothing about the practices of a journal.`}>
        <ol>{s.journals.map((j) => (
          <li key={j.name} className="data grid grid-cols-[1fr_auto] items-center gap-x-4 py-1.5 text-small sm:grid-cols-[17rem_1fr_7.5rem]">
            <Link prefetch={false} className="link leading-tight" href={href({ journal: j.name })}>{j.name}</Link>
            <span aria-hidden="true" className="relative order-3 col-span-2 block h-4 sm:order-none sm:col-span-1"><span className="absolute top-1/2 h-px bg-mute" style={{ left: `${(j.low / wide) * 100}%`, width: `${((j.high - j.low) / wide) * 100}%` }} /><span className="absolute top-1/2 h-2.5 w-2.5 -translate-1/2 rounded-full bg-ink" style={{ left: `${(j.n / j.of / wide) * 100}%` }} /></span>
            <span className="text-right"><b>{per(j.n / j.of)}</b> <span className="text-mute">{num(j.n)}/{num(j.of)}</span></span>
          </li>))}</ol>
      </Section>
    </div>
  );
}
