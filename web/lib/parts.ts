// The parts of the book: the categories of the study's final classification, in its order.
export const CATEGORIES = ["r4", "r3", "r2", "r1", "rep", "dis", "unc", "fal"] as const;
export type Category = (typeof CATEGORIES)[number];
/** "none" stands for matches without a classification, which the site does not show. */
export const PARTS = [...CATEGORIES, "none"] as const;
export type Part = (typeof PARTS)[number];

/** `means` describes what is printed and never why. `study` is the study's own name for the category. */
export const PART: Record<Part, { name: string; means: string; study: string }> = {
  r4: { name: "Different descriptions", study: "Cross-patient attribution", means: "The same image appears in two articles that describe the patient differently." },
  r3: { name: "Shared comparison", study: "Control panel reuse", means: "The same control or comparison image appears beside two different cases." },
  r2: { name: "Different authors", study: "Dual-department duplicate", means: "The same image appears in two articles with no author in common that describe the patient alike." },
  r1: { name: "Authors in common", study: "Repeat case with overlapping authors", means: "The same image appears in two articles with authors in common that describe the patient alike." },
  rep: { name: "Two editions", study: "Same report republished", means: "One report appears in two places, for example as a translation or a parallel edition." },
  dis: { name: "Source named", study: "Disclosed reuse", means: "The later article names the earlier one as the source of the image or of the case." },
  unc: { name: "Open", study: "Confirmed overlap, pattern unclear", means: "The same image appears in two articles, and how they relate is left open." },
  fal: { name: "", study: "False match", means: "" },
  none: { name: "", study: "", means: "" },
};
/** The parts a reader sees. */
export const SHOWN = CATEGORIES.filter((c) => c !== "fal");
/** Parts the front page may draw its examples from: the same patient, a reprint or a credited picture. */
export const EXAMPLES: readonly Category[] = ["r1", "rep", "dis"];
/** Position in the book, from 1. */
export const partNo = (p: Part) => PARTS.indexOf(p) + 1;
export const partAt = (no: number): Part => PARTS[no - 1] ?? "none";
export const partTitle = (p: Part) => PART[p].name;

/** Who settled the category, as recorded in the freeze. */
export const JUDGES = { human: "Classified by hand", astra: "Classified by GPT-6.3 Astra", both: "Classified by hand and by GPT-6.3 Astra" } as const;
export type Judge = keyof typeof JUDGES;

/** What the reviewers wrote about a match. "A" and "B" in the notes are the two articles in the study's order. */
export interface Verdict { category: Category; judge: Judge; by: string | null; note: string; credit: string; caveat: string; first: "earlier" | "later" }

export interface Review {
  pairs: number; articlePairs: number; byEye: number; first: number; blind: number; attribution: number; maximum: number; settled: number; recheck: number; recovered: number; share: number; frozenOn: string;
  /** Plates not published because no person has checked them, and plates shown without images because of a licence. */
  pending?: number; /** Every match the search found, whether or not its plate is published. */ found?: number; unlicensed?: number;
}

/** Kinds of picture, as far as the notes and captions name them. */
export const KINDS = {
  histology: "microscope slides", ct: "CT scans", mri: "MRI scans", xray: "X-rays", photo: "photographs", ultrasound: "ultrasound images",
  angiography: "angiograms", endoscopy: "endoscopy images", nuclear: "nuclear scans", ecg: "heart tracings", eye: "eye images",
} as const;
export type Kind = keyof typeof KINDS;

