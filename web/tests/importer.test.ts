import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import sharp from "sharp";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { cell } from "../lib/csv.ts";
import { parseCsv, readData, toAlterations, toLicense, toTier, wilson } from "../lib/parse.ts";
import { fillMask, measure } from "../lib/pixels.ts";
import type { Facts, ImportedMatch } from "../lib/types.ts";
import { project } from "../lib/zoom.ts";

describe("reading the source", () => {
  it("reads the DATA line and nothing else", () => {
    expect(readData("<p>hi</p>")).toBeNull();
    expect(readData('const DATA={"items":[{"id":"1-2"}]};')!.items).toHaveLength(1);
    expect(() => readData('const DATA={"x":1};')).toThrow("items");
  });
  it("names tiers and alterations, and refuses unknown ones", () => {
    expect(toTier("review")).toBe("weaker");
    expect(() => toTier("new")).toThrow();
    expect(toAlterations("reflection + rotation 12° + unequal scaling", false)).toEqual(["mirrored", "rotated", "stretched"]);
    expect(toAlterations("none detected", false)).toEqual(["none"]);
    expect(toAlterations("cropping", true)).toEqual(["cropped", "inverted"]);
    expect(() => toAlterations("melted", false)).toThrow("melted");
  });
  it("tidies licences, CSV and intervals", () => {
    expect([toLicense("cc by-nc"), toLicense(""), toLicense("other")]).toEqual(["CC BY-NC", "not stated", "other"]);
    expect(parseCsv('a,b\r\n1,"x, ""y"""\r\n')).toEqual([{ a: "1", b: 'x, "y"' }]);
    const [lo, hi] = wilson(3853, 4200);
    expect([lo.toFixed(3), hi.toFixed(3)]).toEqual(["0.909", "0.925"]);
    expect([cell("=SUM(A1)"), cell('a,"b"'), cell(null), cell(3)]).toEqual(["'=SUM(A1)", '"a,""b"""', "", "3"]);
  });
});

describe("images", () => {
  const w = 60, h = 40, make = (f: (x: number, y: number) => number) => Uint8Array.from({ length: w * h * 3 }, (_, i) => { const p = Math.floor(i / 3); return f(p % w, Math.floor(p / w)); });
  it("removes the grey filler but keeps grey inside the picture, even at its edge", () => {
    const img = make((x, y) => (x < 30 ? 128 : x > 50 && y > 15 && y < 25 ? 128 : 200)), m = fillMask(img, w, h, 5, 1);
    expect([m[20 * w + 5], m[5 * w + 45], m[20 * w + 55], m[20 * w + 59]]).toEqual([1, 0, 0, 0]);
    expect(measure(img, img, m, w, h).cover[0]).toBeCloseTo(0.5, 1);
  });
  it("leaves a picture without filler alone", () => { expect(fillMask(make((x) => x * 4), w, h).some(Boolean)).toBe(false); });
  it("sees an inverted copy as negatively correlated", () => { const a = make((x) => x * 4), b = make((x) => 255 - x * 4); expect(measure(a, b, new Uint8Array(w * h), w, h).tone.correlation).toBeCloseTo(-1); });
  it("places a point of a fitted image in its pane", () => { expect(project({ z: 1, x: 0, y: 0 }, { w: 200, h: 100 }, { w: 100, h: 100 }, 0, 0)).toEqual([50, 0]); });
});

describe("the import command", () => {
  let dir = "", src = "", out = "";
  const run = () => execFileSync("node", ["--no-warnings", "scripts/import.ts", `--source=${src}`, `--out=${out}`], { encoding: "utf8" });
  beforeAll(async () => {
    dir = mkdtempSync(join(tmpdir(), "import-")); src = join(dir, "src"); out = join(dir, "out");
    const base = join(src, "results/full_run");
    for (const d of ["review", "results", "validation"]) mkdirSync(join(base, d), { recursive: true });
    const jpg = async (c: string) => `data:image/jpeg;base64,${(await sharp({ create: { width: 80, height: 60, channels: 3, background: c } }).jpeg().toBuffer()).toString("base64")}`;
    const [red, blue] = [await jpg("red"), await jpg("blue")];
    const art = (id: string, date: string) => ({ id, title: `T ${id}`, journal: "J", date, doi: "", authors: [], license: "cc by", caption: ` c ${id} `, label: "Figure 1", patients: [{ age: 40, sex: "male" }] });
    const item = (id: string, earlier: string) => ({ id, a: red, b: blue, a2: red, b2: blue, points: [[0.1, 0.2, 0.3, 0.4]], cluster: null, metrics: { tier: "review", agreement: 0.8, blocks_agreeing: 0.7, blocks: 30, keypoints: 20, overlap_a: 1, overlap_b: 0.5, transform: "cropping", rotation: 0, scale: 1, local_difference: 0, inverted: false },
      A: art("PMC10", "2020-01-01"), B: art("PMC20", "2019-01-01"), links: { earlier, order_known: true, months_apart: 12, shared_authors: [], authors_known: true, later_cites_earlier: false, same_journal: true, same_country: false } });
    writeFileSync(join(base, "review/review_001.html"), `<html>\nconst DATA=${JSON.stringify({ items: [item("10-20", "PMC20"), item("10-21", "PMC10")] })};\n</html>`);
    writeFileSync(join(base, "results/summary.json"), JSON.stringify({ articles: 5, figures: { done: 9 }, panels: { photo: 7 }, verify: { pairs: 100, opened: 10 }, retractions: { checked: "2026-12-24T00:00:00" } }));
    writeFileSync(join(base, "results/annual_denominators.csv"), "frame,year\n5,2020\n");
    writeFileSync(join(base, "results/candidate_pairs.csv"), "pair,tier\n10-20,review\n1-2,layout\n");
    writeFileSync(join(base, "results/review_selection.csv"), "pair,stratum,selected,stratum_size\n10-20,weaker_related,2,2\n");
    writeFileSync(join(base, "validation/summary_test.json"), JSON.stringify({ families: { crop: { n: 10, strong: 9, retrieved: 10 } } }));
    writeFileSync(join(base, "validation/summary_test.md"), "| random pair | 50 | 0/50 (0.0%) | 0 | None |\n");
    run();
  });
  afterAll(() => rmSync(dir, { recursive: true, force: true }));

  it("orders each pair by date, stores images once and counts from the source", () => {
    const db = new DatabaseSync(join(out, "import.sqlite"), { readOnly: true });
    const [x, y] = db.prepare("SELECT json FROM matches ORDER BY rowid").all().map((r) => JSON.parse(r.json as string) as ImportedMatch);
    expect([x!.earlier.article, x!.later.article, x!.moving]).toEqual(["PMC20", "PMC10", "earlier"]);
    expect(x!.points).toEqual([[0.3, 0.4, 0.1, 0.2]]);
    expect([x!.overlapEarlier, x!.overlapLater, x!.tier, x!.later.caption]).toEqual([0.5, 1, "weaker", "c PMC10"]);
    expect(y!.earlier.article).toBe("PMC10");
    expect(x!.later.img.key).toBe(y!.earlier.img.key);
    for (const kind of ["full", "thumb"]) expect(existsSync(join(out, "images", kind, x!.later.img.key.slice(0, 2), `${x!.later.img.key}.webp`))).toBe(true);
    const f = JSON.parse(db.prepare("SELECT json FROM facts").get()!.json as string) as Facts;
    expect([f.prepared, f.flagged, f.flaggedByTier, f.sensitivityAll.found, f.negatives]).toEqual([2, 2, { strong: 0, weaker: 1, layout: 1 }, 9, [{ name: "random pair", n: 50, strong: 0 }]]);
    db.close();
  });
  it("gives the same result when repeated and never touches content.yaml", () => {
    const before = readFileSync("content.yaml", "utf8");
    expect(run()).toContain("Imported 2 matches. 5 image files");
    expect(readFileSync("content.yaml", "utf8")).toBe(before);
  });
});
