import { site } from "@/site.config";
import type { Metadata } from "next";
import Link from "next/link";
import { Tests } from "@/components/charts";
import { getMatch, getOverview, type FullMatch } from "@/lib/db";
import { href } from "@/lib/filters";
import { PART, SHOWN, partTitle, type Judge } from "@/lib/parts";
import { cite, span } from "@/lib/prose";
import { date, imgUrl, num, pct } from "@/lib/words";
import { project } from "@/lib/zoom";

export const metadata: Metadata = { title: "Method", description: "How the images were compared, how many altered copies the software recovers, and where it fails." };

const TESTS: Record<string, string> = {
  "horizontal reflection": "Mirrored left to right", "vertical reflection": "Mirrored top to bottom", "rotation 90": "Turned by 90°", "rotation 180": "Turned by 180°", "rotation 2-15 deg": "Turned by 2 to 15°", "rotation 15-75 deg": "Turned by 15 to 75°",
  "crop to 75% area": "Three quarters of the image left", "crop to 50% area": "Half of the image left", "crop to 25% area": "A quarter of the image left", "crop to 10% area": "A tenth of the image left",
  "resized to 400 px": "Shrunk to 400 pixels", "resized to 200 px": "Shrunk to 200 pixels", "unequal x/y scaling": "Stretched in one direction", "re-encoded (JPEG 90)": "Saved again at high quality", "JPEG quality 20": "Saved again at poor quality",
  "brightness/contrast/gamma": "Brightness and contrast changed", "contrast inversion": "Inverted, black for white", "added annotations": "Arrows or lettering added", "combined republication": "Cropped, resized, toned and annotated", "combined + reflection": "The same, and mirrored", "inside unsplit montage": "Buried in a larger figure",
};

export default async function Method() {
  const o = await getOverview(), s = o.study, v = o.review, ex = o.home.opener ? await getMatch(o.home.opener) : null;
  const all = s.sensitivityAll, neg = (n: string) => s.negatives.find((x) => x.name === n), random = neg("random pair");
  const judged = (k: Judge) => o.judges.find((j) => j.k === k)?.n ?? 0;
  return (
    <div className="wrap">
      <h1 className="title">How the search was done</h1>
      <div className="prose">
        <p>We started from {num(s.articles)} case reports in PubMed Central, published {span(o)}, which contain {num(s.figures)} figures between them. Journals like to print several pictures as one, so each figure was first cut along the white or black gutters between its panels. Charts, tables and panels with too little in them to compare were dropped, and {num(s.images)} images remained.</p>
        <p>Each image is reduced to at most 160 landmarks, placed where the texture is distinctive, such as the fork of a vessel, the edge of a nucleus or a scratch on a slide. Landmarks survive cropping, turning and recompression, and the software also looks each one up in its mirrored and inverted form. An article is only compared with articles that came out before it. When two images have at least six landmarks in the same arrangement, the pair goes on to a closer comparison, which happened {num(s.candidatePairs)} times.</p>
        {ex && ex.m.points.length > 0 && <figure><Points ex={ex} /><figcaption>{num(ex.m.points.length)} of the {num(ex.m.keypoints)} landmarks shared by two figures, one from {cite(ex.earlier.journal, ex.earlier.date)} and one from {cite(ex.later.journal, ex.later.date)}. <Link className="link" href={`/match/${ex.m.id}`}>Plate {num(ex.no)}</Link></figcaption></figure>}
        <p>For the closer comparison, one image is turned and scaled until its landmarks sit on those of the other, and the fine texture is then compared block by block. We call a match strong when at least 15 landmarks fit and the texture agrees closely in most of at least 12 blocks.</p>
        <h2>Templates</h2>
        <p>Medical images are full of things that repeat. An eye scanner prints the same frame, the same logo and the same colour scale whoever sat in front of it, and one such printout would match every other printout from the same machine. The software therefore measures how much of the visible content still differs once two images are aligned, and when that exceeds a quarter the pair is set aside.</p>
        <h2>Recovering copies we made ourselves</h2>
        <p>To measure how much the search finds, we altered images from the collection in {num(s.sensitivity.length)} different ways and searched for the originals among all the others. It returned a strong match for {num(all.found)} of {num(all.n)} altered copies, or {pct(all.found / all.n)} (95% confidence interval {pct(all.low)} to {pct(all.high)}).</p>
        <figure><Tests rows={s.sensitivity.map((r) => ({ ...r, name: TESTS[r.name] ?? r.name }))} /></figure>
        {random && <p>Among {num(random.n)} random pairs of images, {random.strong === 0 ? "none came back as a strong match" : `${num(random.strong)} came back as strong matches`}.</p>}
        {v && <>
          <h2>Reading the pairs</h2>
          <p>The search brought back {num(v.pairs)} strong matches between {num(v.articlePairs)} pairs of articles. The adjudicator went through {num(v.first)} of them by eye.</p>
          <p>To test the classification, {num(v.blind)} pairs were read afresh by GPT-6.3 Astra, which had the pictures, the articles with their captions and references, and the supplementary pages, but none of the earlier verdicts. A further reading was given to {num(v.attribution)} pairs in which the picture seemed to be credited, since citing an article is a different thing from saying that a picture comes from it. It asked three separate questions: whether the picture is the same, whether its source is named, and whether both articles give it to the same patient.</p>
          <p>{num(v.maximum)} pairs that were still open went back to Astra at its highest setting with the complete PDFs, and the adjudicator settled {num(v.settled)} others. Last came the {num(v.recheck)} pairs that only the models had called false. The adjudicator looked at every one and found {num(v.recovered)} to be the same picture after all. In total {num(v.byEye)} of the {num(v.pairs)} pairs, or {pct(v.share, 0)}, were reviewed by eye{v.frozenOn && <>, and the result was closed on {date(v.frozenOn)}</>}.</p>
          <p>We found {num(v.found ?? o.shown)} pairs that show the same picture and arranged them in seven categories. Of the plates published here, <Link className="link" href={href({ judge: "human" })}>{num(judged("human"))}</Link> were classified by hand, <Link className="link" href={href({ judge: "astra" })}>{num(judged("astra"))}</Link> by Astra and <Link className="link" href={href({ judge: "both" })}>{num(judged("both"))}</Link> by both, which is stated on every plate.</p>
          {!!v.pending && <p>{num(v.pending)} of the pairs were placed in “{partTitle("r4")}” by Astra alone. They are not published, because no person has checked them. Plate numbers skip them.</p>}
          <dl>{SHOWN.map((c) => <div key={c} className="py-1.5"><dt className="inline"><Link className="link" href={href({ cat: [c] })}>{partTitle(c)}</Link> </dt><dd className="inline">{PART[c].means}</dd></div>)}</dl>
          <p>Each category describes what two articles have printed and is not a finding of misconduct. The classification can contain errors. <a className="link" href={site.contact} rel="noopener">Contact us</a></p>
        </>}
      </div>
    </div>
  );
}

function Points({ ex }: { ex: FullMatch }) {
  const { earlier: e, later: l, points } = ex.m, W = 500, gap = 10, h = Math.round(Math.max((W * e.img.h) / e.img.w, (W * l.img.h) / l.img.w)), v = { z: 1, x: 0, y: 0 }, pane = { w: W, h };
  return (
    <svg viewBox={`0 0 ${2 * W + gap} ${h}`} role="img" aria-label="Two images next to each other with lines joining the landmarks they share" className="w-full">
      <image href={imgUrl(e.img.key)} width={W} height={h} /><image href={imgUrl(l.img.key)} x={W + gap} width={W} height={h} />
      {points.map(([xa, ya, xb, yb], i) => { const [ax, ay] = project(v, pane, e.img, xa, ya), [bx, by] = project(v, pane, l.img, xb, yb), x = W + gap + bx; return <g key={i} stroke="#fff" fill="none" strokeWidth="1.2"><path d={`M${ax} ${ay}L${x} ${by}`} opacity=".6" /><circle cx={ax} cy={ay} r="6" strokeWidth="2.2" /><circle cx={x} cy={by} r="6" strokeWidth="2.2" /></g>; })}
    </svg>
  );
}
