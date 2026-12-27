import type { Article, ImportedMatch } from "@/lib/types";
import { licenceName } from "@/lib/licences";
import { patient } from "@/lib/words";

/** Only what the viewer needs goes to the browser. */
export const slim = (m: ImportedMatch) => ({ id: m.id, withheld: m.withheld, orderKnown: m.orderKnown, earlier: m.earlier, later: m.later, points: m.points, moving: m.moving, tone: m.tone });

/** The study stores shared authors as "surname initial", for example "abiko k". */
function key(n: string) { const p = n.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").trim().split(/\s+/); return p.length > 1 ? `${p.at(-1)} ${p[0]![0]}` : (p[0] ?? ""); }
export function AuthorNames({ a, shared }: { a: Article; shared: string[] }) {
  if (!a.authors.length) return <>No authors listed</>;
  const s = new Set(shared), names = a.authors.map((n, i) => <span key={i}>{i > 0 && ", "}{s.has(key(n)) ? <span className="font-bold text-ink">{n}</span> : n}</span>);
  return names.length <= 12 ? <>{names}</> : <>{names.slice(0, 12)}<details className="inline"><summary className="link ml-1 inline">and {names.length - 12} more</summary>{names.slice(12)}</details></>;
}
export function Originals({ a, centred }: { a: Article; centred?: boolean }) {
  const c = "link inline-flex min-h-7 items-center";
  return <p className={`flex flex-wrap gap-x-4 ${centred ? "justify-center" : ""}`}>{a.doi && <a className={c} href={`https://doi.org/${a.doi}`} rel="noopener">Published version</a>}<a className={c} href={`https://pmc.ncbi.nlm.nih.gov/articles/${a.id}/`} rel="noopener">{a.id}</a><span className="inline-flex min-h-7 items-center text-mute">{a.licenseUrl ? <a className="link" href={a.licenseUrl} rel="license noopener">{licenceName(a.licenseUrl)}</a> : a.license.startsWith("CC") ? `${a.license}, version not stated` : "No open licence stated"}</span></p>;
}
export const patients = (a: Article) => (a.patients.length ? `Patient${a.patients.length > 1 ? "s" : ""}: ${a.patients.map(patient).join("; ")}` : null);
