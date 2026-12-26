import { line } from "@/lib/csv";
import { env, exportRows } from "@/lib/db";
import { parseFilters } from "@/lib/filters";
import { KINDS, partTitle, type Verdict } from "@/lib/parts";
import type { Article, ImportedMatch } from "@/lib/types";

const side = (s: string) => ["article", "title", "journal", "date", "doi", "authors", "countries", "licence", "figure"].map((c) => `${s}_${c}`);
const HEAD = ["plate", "match", "category", "classified_by", "picture", "reviewer_note", "credit", "remark", "note", ...side("earlier"), ...side("later"), "months_apart", "shared_authors", "same_journal", "alterations", "rotation", "scale", "matching_points", "share_of_areas_agreeing", "areas_compared", "agreement", "group"];
const CHUNK = 500;

export async function GET(req: Request) {
  const u = new URL(req.url), params: Record<string, string[]> = {};
  for (const k of new Set(u.searchParams.keys())) params[k] = u.searchParams.getAll(k);
  const f = parseFilters(params), enc = new TextEncoder(), { DB } = await env();
  let offset = -1;
  const body = new ReadableStream<Uint8Array>({
    async pull(c) {
      if (offset < 0) { c.enqueue(enc.encode("\uFEFF" + line(HEAD))); offset = 0; return; }
      const rows = await exportRows(DB, f, CHUNK, offset);
      offset += CHUNK;
      if (rows.length) c.enqueue(enc.encode(rows.map((r) => {
        const m = JSON.parse(r.json) as ImportedMatch;
        const art = (j: string, label: string) => { const a = JSON.parse(j) as Article; return [a.id, a.title, a.journal, a.date, a.doi, a.authors.join("; "), a.countries.join("; "), a.license, label]; };
        const v = r.verdict ? (JSON.parse(r.verdict) as Verdict) : null;
        return line([r.no, r.id, v && partTitle(v.category), v && { human: "human", astra: "GPT-6.3 Astra", both: "human and GPT-6.3 Astra" }[v.judge], r.kind && KINDS[r.kind], v?.note, v?.credit, v?.caveat, r.note, ...art(r.ej, m.earlier.label), ...art(r.lj, m.later.label), m.monthsApart, m.authorsKnown ? m.sharedAuthors.join("; ") : null, m.sameJournal,
          m.alterations.join("; "), m.rotation, m.scale, m.keypoints, m.blocksAgreeing, m.blocks, m.agreement, m.cluster]);
      }).join("")));
      if (rows.length < CHUNK) c.close();
    },
  });
  return new Response(body, { headers: { "Content-Type": "text/csv; charset=utf-8", "Content-Disposition": 'attachment; filename="matches.csv"', "Cache-Control": "no-store" } });
}
