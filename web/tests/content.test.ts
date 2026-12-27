import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { kindOf, plainVerbs, withNames, parseFreeze, toEntry } from "../lib/freeze.ts";
import { ContentError, parseContent, type Known } from "../lib/content.ts";
import type { Verdict } from "../lib/parts.ts";
import { ORDER, parseFilters, toQuery, where, type RawParams } from "../lib/filters.ts";
import { buildSite } from "../lib/site-data.ts";
import { creditIn, licenceName, licenceUrl, restricted } from "../lib/licences.ts";
import { article, facts, match } from "./helpers.ts";

const articles = new Map([
  article("PMC1", { title: "Heart scan", journal: "Heart" }), article("PMC2", { year: 2021, date: "2021-05-01", authors: ["Li Wei"], countries: ["China"] }),
  article("PMC3", { license: "CC BY-NC-ND", year: 2022, date: "2022-01-01" }), article("PMC4", { title: "=Odd, \"title\"", year: 2023, date: "2023-01-01" }),
].map((a) => [a.id, a]));
const matches = [
  match("1-2", "PMC1", "PMC2", "strong", { cluster: 7, keypoints: 90 }), match("1-3", "PMC1", "PMC3", "weaker", { cluster: 7, sharedAuthors: ["li w"], monthsApart: 30 }),
  match("3-4", "PMC3", "PMC4", "layout", { alterations: ["mirrored", "rotated"], keypoints: 70 }),
];
const known: Known = { matches: new Set(matches.map((m) => m.id)), articles: new Set(articles.keys()), licences: new Set(["CC BY", "CC BY-NC-ND"]) };
const COLUMNS = ["id", "final_category", "final_source", "context_review_flag", "previous_reviewer", "human_false_review", "original_AI", "original_AI_summary", "validation_reason", "blind_validation", "credit_and_citation", "limitation", "max_v2_reason", "max_v2_limitations", "third_pass_status", "third_pass_reason", "step1_source", "pmc_A", "pmc_B"];
const raw = (over: Record<string, string>) => ({ ...Object.fromEntries(COLUMNS.map((c) => [c, ""])), pmc_A: "PMC1", pmc_B: "PMC2", ...over }) as Record<string, string>;
const csvOf = (...rows: Record<string, string>[]) => [COLUMNS.join(","), ...rows.map((r) => COLUMNS.map((c) => `"${raw(r)[c]!.replaceAll('"', '""')}"`).join(","))].join("\n");
const build = (yaml: string, freeze = "") => {
  const site = buildSite(matches, articles, facts, parseContent(yaml, known), "2026-01-01", freeze ? parseFreeze(freeze, known.matches) : null), db = new DatabaseSync(":memory:");
  for (const q of site.sql) db.exec(q);
  const ids = (p: RawParams = {}) => { const f = parseFilters(p), w = where(f); return db.prepare(`SELECT m.id FROM matches m ${w.sql} ORDER BY ${ORDER[f.sort]}`).all(...w.params).map((r) => r.id); };
  return { site, db, ids };
};

describe("content.yaml", () => {
  it("shows everything, unreviewed, by default", () => {
    const { ids, site } = build("");
    expect(ids()).toEqual(["1-2", "3-4", "1-3"]);
    expect(site.byStatus).toEqual({ unreviewed: 3, confirmed: 0, false_positive: 0 });
  });
  it("hides by match, article, tier and licence", () => {
    expect(build("hide: [1-2]").ids()).toEqual(["3-4", "1-3"]);
    expect(build("hide: [PMC1]").ids()).toEqual(["3-4"]);
    expect(build("hide: [layout]").ids()).toEqual(["1-2", "1-3"]);
    expect(build("hide: [licence CC BY-NC-ND]").ids()).toEqual(["1-2"]);
  });
  it("leaves no trace of hidden matches: images, articles, search and group sizes", () => {
    const { db, site } = build("hide: [PMC3]"), hidden = matches[1]!;
    expect(site.images.has(hidden.later.img.key)).toBe(false);
    expect(db.prepare("SELECT count(*) n FROM images WHERE key=?").get(hidden.later.img.key)!.n).toBe(0);
    expect(db.prepare("SELECT id FROM articles ORDER BY id").all().map((r) => r.id)).toEqual(["PMC1", "PMC2"]);
    expect(db.prepare("SELECT grp_articles g FROM matches").get()!.g).toBe(2);
    expect(site.sql.join()).not.toContain("PMC3");
  });
  it("lets the more specific rule win", () => {
    expect(build("hide: [strong, weaker, layout]\nshow: [1-3]").ids()).toEqual(["1-3"]);
    expect(build("hide: [false_positive]\nfalse_positive: [PMC1]\nconfirmed: [1-2]").ids()).toEqual(["1-2", "3-4"]);
  });
  it("sets status and notes", () => {
    const { db } = build("confirmed: [1-2]\nfalse_positive: [layout]\nnotes:\n  1-2: Credited, in the caption\n  PMC1: Corrected");
    expect(db.prepare("SELECT id,status,note FROM matches ORDER BY rid").all().map((r) => ({ ...r }))).toEqual([
      { id: "1-2", status: "confirmed", note: "Credited, in the caption" }, { id: "1-3", status: "unreviewed", note: null }, { id: "3-4", status: "false_positive", note: null }]);
    expect(db.prepare("SELECT note FROM articles WHERE id='PMC1'").get()!.note).toBe("Corrected");
  });
  it.each([["hide: [9-9]", "9-9"], ["hidden: [1-2]", "unknown section"], ["hide: [1-2]\nshow: [1-2]", "both hide and show"], ["confirmed: [1-2]\nfalse_positive: [1-2]", "both confirmed and false_positive"], ["hide: 1-2", "must be a list"], ["notes:\n  PMC99: x", "PMC99"], ["hide: [", ""]])("refuses %j", (yaml, message) => {
    expect(() => parseContent(yaml, known)).toThrow(ContentError);
    expect(() => parseContent(yaml, known)).toThrow(message);
  });
  it("picks another example when the chosen one is hidden", () => { expect(build("hide: [1-2]\nhome:\n  opener: 1-2").site.opener).toBe(null); });
  it("accepts the shape of the file in this repository", () => {
    const src = readFileSync("content.yaml", "utf8"), ids = new Set(src.match(/\b\d+-\d+\b/g) ?? []), arts = new Set(src.match(/\bPMC\d+\b/g) ?? []);
    expect(() => parseContent(src, { matches: ids, articles: arts, licences: new Set(src.match(/CC BY[A-Z-]*/g) ?? []) })).not.toThrow();
  });
});

describe("rights and review", () => {
  const image = (b: ReturnType<typeof build>, id: string) => b.db.prepare("SELECT e_img,l_img,withheld,json FROM matches WHERE id=?").get(id) as { e_img: string; l_img: string; withheld: string | null; json: string };
  const freeze = csvOf({ id: "1-2", final_category: "1", validation_reason: "One scan." }, { id: "3-4", final_category: "5", validation_reason: "One report." });
  it("keeps the model's own \"different descriptions\" off the site until a person has checked them, without renumbering", () => {
    const b = build("", freeze), no = (x: typeof b, id: string) => x.db.prepare("SELECT no FROM matches WHERE id=?").get(id)?.no;
    expect([b.ids(), b.site.pending]).toEqual([["3-4", "1-3"], ["1-2"]]);
    const back = build("reviewed: [1-2]", freeze);
    expect([back.ids(), back.site.pending, no(back, "3-4")]).toEqual([["1-2", "3-4", "1-3"], [], no(b, "3-4")]);
    expect(back.db.prepare("SELECT judge FROM matches WHERE id='1-2'").get()!.judge).toBe("both");
    expect(build("category:\n  1-2: r1", freeze).ids()).toContain("1-2");
    expect(() => parseContent("reviewed: [PMC1]", known)).toThrow("match IDs only");
  });
  it("keeps every number when a plate is hidden by name or moved to another part", () => {
    const two = csvOf({ id: "1-2", final_category: "4", validation_reason: "One scan." }, { id: "3-4", final_category: "5", validation_reason: "One report." });
    const no = (b: ReturnType<typeof build>, id: string) => b.db.prepare("SELECT no FROM matches WHERE id=?").get(id)?.no;
    const plain = build("", two), less = build("hide: [1-2]", two), moved = build("category:\n  1-2: dis", two);
    expect([no(less, "1-2"), no(less, "3-4"), no(moved, "1-2"), no(moved, "3-4")]).toEqual([undefined, no(plain, "3-4"), no(plain, "1-2"), no(plain, "3-4")]);
    expect(moved.ids()).toEqual(["3-4", "1-2", "1-3"]);
    const credited = csvOf({ id: "1-2", final_category: "4", validation_reason: "One scan.", credit_and_citation: "Neither cites the other." });
    const credit = (yaml: string) => JSON.parse(build(yaml, credited).db.prepare("SELECT verdict FROM matches WHERE id='1-2'").get()!.verdict as string).credit;
    expect([credit(""), credit("category:\n  1-2: dis")]).toEqual(["Neither cites the other.", ""]);
    expect(build("hide: [1-2]", two).site.images.size).toBeLessThan(plain.site.images.size);
  });
  it("prints neither abstract nor caption of an article without an open licence", () => {
    const a = new Map(articles).set("PMC2", article("PMC2", { license: "other", abstract: "All of it." })).set("PMC1", article("PMC1", { abstract: "Free." }));
    const sql = buildSite(matches, a, facts, parseContent("", known), "2026-01-01").sql.join("\n");
    expect([sql.includes("All of it."), sql.includes("Free.")]).toEqual([false, true]);
    const db = new DatabaseSync(":memory:"); db.exec(sql);
    const m = JSON.parse(db.prepare("SELECT json FROM matches WHERE id='1-2'").get()!.json as string);
    expect([m.earlier.caption, m.later.caption]).toEqual(["A scan", ""]);
  });
  it("serves no adaptation of an image under a no-derivatives licence", () => {
    const b = build("");
    const keys = (id: string) => { const m = JSON.parse(image(b, id).json); return [m.earlier.aligned.key, m.later.aligned.key]; };
    expect([keys("1-3"), keys("3-4")]).toEqual([["", ""], ["", ""]]);
    expect(keys("1-2").every(Boolean)).toBe(true);
    expect([image(b, "1-3").e_img !== "", b.site.images.has(""), b.site.images.size]).toEqual([true, false, 8]);
  });
  it("withholds images whose licence is unclear or whose caption names another owner", () => {
    const a = new Map(articles).set("PMC2", article("PMC2", { license: "other" }));
    const made = (list: typeof matches, arts = articles) => buildSite(list, new Map(arts), facts, parseContent("", known), "2026-01-01");
    expect(made(matches, a)).toMatchObject({ unlicensed: 1, withheld: 0 });
    const owned = match("1-2", "PMC1", "PMC2"); owned.later.caption = "A scan. Reprinted with permission from Smith et al.";
    const free = match("1-2", "PMC1", "PMC2"); free.later.caption = "A scan. Reproduced from Smith et al. under CC BY 4.0.";
    expect([made([owned]).unlicensed, made([owned]).images.size, made([free]).unlicensed]).toEqual([1, 0, 0]);
  });
  it("keeps a private image off every plate, also when the private plate is waiting for review", () => {
    const shared = match("3-4", "PMC1", "PMC4"), secret = match("1-2", "PMC1", "PMC2"); shared.earlier.img = secret.earlier.img;
    const site = buildSite([secret, shared], new Map(articles), facts, parseContent("private: [1-2]", known), "2026-01-01", parseFreeze(freeze, known.matches));
    expect([site.pending, site.withheld, site.images.size]).toEqual([["1-2"], 1, 0]);
  });
  it.each([
    ["https://creativecommons.org/licenses/by-nc-nd/4.0/", "https://creativecommons.org/licenses/by-nc-nd/4.0/", "CC BY-NC-ND 4.0"],
    ["http://creativecommons.org/licenses/by/3.0/us", "https://creativecommons.org/licenses/by/3.0/", "CC BY 3.0"],
    ["Creative Commons Attribution-NonCommercial 4.0 International License", "https://creativecommons.org/licenses/by-nc/4.0/", "CC BY-NC 4.0"],
  ])("reads the exact licence in %j", (text, url, name) => { expect([licenceUrl(text), licenceName(url)]).toEqual([url, name]); });
  it("finds printed credits, not patient consent", () => {
    expect(creditIn("Smear with schistocytes. Images courtesy of Dr. Peter Pytel. Bar 5 mm.")).toBe("Images courtesy of Dr. Peter Pytel.");
    expect(creditIn("A rash. Permission was obtained from the patient. The mass was taken from the left lobe.")).toBe("");
    expect([licenceUrl("All rights reserved"), restricted("Copyright © 2023 Smith"), restricted("Reproduced under CC BY 4.0, with permission")]).toEqual([null, true, false]);
  });
});

describe("the final classification", () => {
  const seen = "Fig. 1 matches Fig. 2. A describes a 24-year-old woman, B a 60-year-old man. Both show the same radiograph.";
  const file = csvOf({ id: "1-2", final_category: "1", validation_reason: seen, previous_reviewer: "AA", final_source: "Unchanged third-pass baseline" }, { id: "1-3", final_category: "8", human_false_review: "8" }, { id: "3-4", final_category: "5", validation_reason: "One report in two languages.", pmc_A: "PMC4" });
  const row = (b: ReturnType<typeof build>, id: string) => { const r = b.db.prepare("SELECT part,kind,verdict FROM matches WHERE id=?").get(id)!; return { ...r, verdict: JSON.parse(r.verdict as string) } as Record<string, unknown> & { verdict: Verdict }; };
  it("sorts the plates into parts, in the study's order", () => {
    const b = build("hide: [part fal]", file);
    expect(b.ids()).toEqual(["1-2", "3-4"]);
    expect([b.ids({ cat: "r4" }), b.ids({ cat: "rep" }), b.ids({ cat: "bogus" }), b.ids({ kind: "xray" })]).toEqual([["1-2"], ["3-4"], ["1-2", "3-4"], ["1-2"]]);
    expect(row(b, "1-2")).toMatchObject({ part: 1, kind: "xray", verdict: { by: "Astra", note: seen.replace("A describes", "Müller describes").replace("B a", "Wei a"), first: "earlier" } });
    expect(row(b, "3-4").verdict.first).toBe("later");
    expect(row(build("category:\n  1-2: dis", file), "1-2").part).toBe(6);
  });
  it("records who adjudicated, as the freeze does", () => {
    const judge = (final_source: string, previous_reviewer = "Codex") => toEntry(raw({ final_category: "1", final_source, previous_reviewer })).judge;
    expect([judge("Unchanged third-pass baseline", "AA"), judge("Unchanged third-pass baseline"), judge("AA Step 1"), judge("Astra Max", "AA"), judge("AA image confirmation + Astra Max context")]).toEqual(["human", "astra", "human", "astra", "both"]);
  });
  it("counts the review from the file", () => { expect(parseFreeze(file, known.matches).review).toMatchObject({ pairs: 3, byEye: 2, first: 1, blind: 2, recheck: 1, recovered: 0 }); });
  it("holds back whatever still needs a check, unless content.yaml names it", () => {
    const flagged = csvOf({ id: "1-2", final_category: "1", validation_reason: seen, final_source: "AA Step 1", context_review_flag: "Check conflicting assignments" }, { id: "1-3", final_category: "4", validation_reason: "Fig. 1 and Fig. 2 appear to share the scan." }, { id: "3-4", final_category: "4", validation_reason: seen, limitation: "Exact image identity remains uncertain." });
    expect([build("", flagged).ids(), build("", flagged).site.held, build("show: [1-2]", flagged).ids()]).toEqual([[], 3, ["1-2"]]);
  });
  it("prints no sentence that judges the authors, and no internal codes", () => {
    const e = toEntry(raw({ final_category: "1", validation_reason: "The scans match. This is misleading. The packet is short. Ages differ.", credit_and_citation: "Undisclosed reuse. Neither cites the other." }));
    expect([e.note, e.credit]).toEqual(["The scans match. Ages differ.", "Neither cites the other."]);
  });
  it("does not use a reading that the final review overturned", () => {
    expect(toEntry(raw({ final_category: "4", blind_validation: "8", validation_reason: "The images differ.", max_v2_reason: "Both show one scan." })).note).toBe("Both show one scan.");
    expect(toEntry(raw({ final_category: "4", blind_validation: "8", validation_reason: "The images differ.", original_AI: "1", original_AI_summary: "Two patients." })).note).toBe("");
  });
  it.each([
    ["A Fig. 2 matches B Fig. 1. A describes a man, B a woman.", "Liang Fig. 2 matches Rana Fig. 1. Liang describes a man, Rana a woman."],
    ["B’s caption cites A. A second scan differs. A previous case.", "Rana’s caption cites Liang. A second scan differs. A previous case."],
    ["Panels A and B match. Panel A, hepatitis B and B cells.", "Panels A and B match. Panel A, hepatitis B and B cells."],
    ["A Fig. 2K and B Fig. 1H share a cell.", "Liang Fig. 2K and Rana Fig. 1H share a cell."],
    ["Same woman (A age 20, B age 21). Figure 1A shows A–C.", "Same woman (Liang age 20, Rana age 21). Figure 1A shows A–C."],
  ])("names the authors in %j", (from, to) => { expect(withNames(from, "Liang", "Rana")).toBe(to); });
  it("prefers plain verbs", () => { expect(plainVerbs("B reuses the photo, which is reused twice")).toBe("B prints the photo, which is printed again twice"); });
  it("recognises pictures", () => {
    expect([kindOf("The axial CT and the CT scan match", ""), kindOf("Respectively similar", "Chest X-ray"), kindOf("CT and MRI", ""), kindOf("", "")]).toEqual(["ct", "xray", null, null]);
  });
  it.each([[csvOf({ id: "9-9", final_category: "1" }), "line 2: unknown match"], [csvOf({ id: "1-2", final_category: "9" }), 'line 2: unknown category "9"'], [csvOf({ id: "1-2", final_category: "1" }, { id: "1-2", final_category: "2" }), "line 3: match 1-2 appears twice"], ["id\n1-2,3\n", "missing column"]])("refuses a bad file: %#", (bad, message) => { expect(() => build("", bad)).toThrow(message); });
});

describe("search and filters", () => {
  const { ids } = build("");
  it.each<[RawParams, string[]]>([
    [{ q: "heart sc" }, ["1-2", "1-3"]], [{ q: "muller" }, ["1-2", "3-4", "1-3"]], [{ q: "wei li" }, ["1-2"]], [{ q: "https://doi.org/10.1000/pmc4" }, ["3-4"]], [{ q: "PMC3" }, ["3-4", "1-3"]], [{ q: '"; DROP' }, []], [{ q: "***" }, []],
    [{ tier: "strong,layout" }, ["1-2", "3-4"]], [{ tier: ["strong", "weaker"] }, ["1-2", "1-3"]], [{ from: "2022", to: "2022" }, ["1-3"]], [{ journal: "heart" }, ["1-2", "1-3"]], [{ country: "China" }, ["1-2"]],
    [{ authors: "shared" }, ["1-3"]], [{ authors: "none" }, ["1-2", "3-4"]], [{ min: "13" }, ["1-3"]], [{ max: "12" }, ["1-2", "3-4"]], [{ change: "mirrored" }, ["3-4"]], [{ group: "7" }, ["1-2", "1-3"]], [{ article: "PMC4" }, ["3-4"]], [{ sort: "oldest" }, ["1-2", "1-3", "3-4"]],
  ])("%j", (p, expected) => { expect(ids(p)).toEqual(expected); });
  it("turns every state into a URL and back", () => {
    const f = parseFilters({ q: "a & b, c", tier: "strong", status: "confirmed", change: "none", from: "2019", journal: "A, B", authors: "none", min: "0", group: "small", cat: "r4,none", sort: "gap", view: "table", page: "3" });
    expect(parseFilters(Object.fromEntries(new URLSearchParams(toQuery(f))))).toEqual(f);
    expect(toQuery(parseFilters({}))).toBe("");
  });
  it("ignores nonsense in the URL", () => { expect(toQuery(parseFilters({ tier: "x", from: "abc", page: "-1", sort: "constructor", group: "1 OR 1", article: "x'" }))).toBe(""); });
});
