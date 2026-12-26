import type { Article, Facts, ImportedMatch, Tier } from "../lib/types.ts";
export const article = (id: string, over: Partial<Article> = {}): Article => ({ id, title: `Title of ${id}`, journal: "Cureus", date: "2020-05-01", year: 2020, doi: `10.1000/${id.toLowerCase()}`, pmid: "1", authors: ["Zoë Müller"], countries: ["France"], license: "CC BY", abstract: null, patients: [], ...over });
let n = 0;
export function match(id: string, earlier: string, later: string, tier: Tier = "strong", over: Partial<ImportedMatch> = {}): ImportedMatch {
  const side = (a: string) => ({ article: a, label: "Figure 1", caption: "A scan", img: { key: `k${++n}`, w: 100, h: 80 }, aligned: { key: `k${++n}`, w: 100, h: 80 } });
  return { id, tier, earlier: side(earlier), later: side(later), moving: "later", orderKnown: true, monthsApart: 12, sharedAuthors: [], authorsKnown: true, laterCitesEarlier: false, sameJournal: true, sameCountry: true, points: [], alterations: ["cropped"], transform: "cropping", rotation: 0, scale: 1, agreement: 0.9, blocks: 20, blocksAgreeing: 0.9, keypoints: 50, overlapEarlier: 1, overlapLater: 1, localDifference: 0, cluster: null, tone: { fixedMean: 0.5, fixedSd: 0.2, movingMean: 0.5, movingSd: 0.2, correlation: 1 }, cover: [0, 0, 1, 1], ...over };
}
export const facts = { articles: 10 } as Facts;
