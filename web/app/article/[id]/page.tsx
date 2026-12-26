import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Wall } from "@/components/cards";
import { Originals, patients } from "@/components/match-parts";
import { getArticle } from "@/lib/db";
import { href } from "@/lib/filters";
import { cite } from "@/lib/prose";
import { num, plural } from "@/lib/words";
type Props = { params: Promise<{ id: string }> };
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const r = await getArticle((await params).id);
  return r ? { title: r.article.title, description: `${plural(r.total, "match", "matches")} involving this article from ${cite(r.article.journal, r.article.date)}.` } : { title: "Article not found" };
}
export default async function ArticlePage({ params }: Props) {
  const r = await getArticle((await params).id);
  if (!r) notFound();
  const a = r.article;
  return (
    <div className="wrap">
      <h1 className="title">{a.title}</h1>
      <div className="column space-y-tight text-center">
        <p>{a.authors.join(", ") || "No authors listed"}{a.countries.length > 0 && ` (${a.countries.join(", ")})`}</p><p>{cite(a.journal, a.date)}</p>{patients(a) && <p className="text-mute">{patients(a)}</p>}<Originals a={a} centred />{r.note && <p>{r.note}</p>}
        {a.abstract && <details><summary className="link min-h-11 py-2">Abstract</summary><p className="text-left">{a.abstract}</p></details>}
      </div>
      <h2 className="heading mt-section mb-block">{r.total === 1 ? "One match involves this article" : `${num(r.total)} matches involve this article`}</h2>
      <Wall named rows={r.rows} to={(x, i) => `/match/${x.id}?${new URLSearchParams({ list: `article=${a.id}`, n: String(i + 1) })}`} />
      {r.total > r.rows.length && <p className="mt-block text-center"><Link className="link" href={href({ article: a.id })}>All {num(r.total)}</Link></p>}
    </div>
  );
}
