export const TIERS = ["strong", "weaker", "layout"] as const;
export type Tier = (typeof TIERS)[number];
export const STATUSES = ["unreviewed", "confirmed", "false_positive"] as const;
export type Status = (typeof STATUSES)[number];
export const ALTERATIONS = ["cropped", "rotated", "mirrored", "stretched", "inverted", "none"] as const;
export type Alteration = (typeof ALTERATIONS)[number];

export interface Patient { age: number | null; sex: string | null }

export interface Article {
  id: string; title: string; journal: string; date: string; year: number;
  doi: string | null; pmid: string | null; authors: string[]; countries: string[];
  license: string; /** Address of the exact licence, when PubMed Central gives one. */ licenseUrl?: string | null; abstract: string | null; patients: Patient[];
}

/** One published image and its size in pixels. `key` names the file in the image store. */
export interface Img { key: string; w: number; h: number }

/**
 * How to even out brightness between two registered images before tinting them.
 * Means and spreads are measured only where both images have content (0 to 1).
 */
export interface Tone { fixedMean: number; fixedSd: number; movingMean: number; movingSd: number; correlation: number }

export interface Side { article: string; label: string; caption: string; img: Img; aligned: Img; /** Credit or permission printed with the figure. */ credit?: string }
/** Why a plate has no images. */
export type Withheld = "privacy" | "licence";

export interface ImportedMatch {
  id: string; tier: Tier; withheld?: Withheld;
  earlier: Side; later: Side;
  /** Which side was warped onto the other. */
  moving: "earlier" | "later";
  orderKnown: boolean; monthsApart: number | null;
  sharedAuthors: string[]; authorsKnown: boolean; laterCitesEarlier: boolean;
  sameJournal: boolean; sameCountry: boolean;
  /** Matching points as [x, y] in the earlier image, then [x, y] in the later one, from 0 to 1. */
  points: [number, number, number, number][];
  alterations: Alteration[]; transform: string; rotation: number; scale: number;
  agreement: number; blocks: number; blocksAgreeing: number; keypoints: number;
  overlapEarlier: number; overlapLater: number; localDifference: number;
  cluster: number | null; tone: Tone;
  /** Part of the shared frame the warped image covers: x0, y0, x1, y1 from 0 to 1. */
  cover: [number, number, number, number];
}

export interface Facts {
  articles: number; figures: number; images: number; candidatePairs: number; opened: number;
  flagged: number; flaggedByTier: Record<Tier, number>; prepared: number; checkedOn: string;
  /** How the prepared matches were picked: `taken` out of `of` in each stratum. */
  selection: Record<string, { taken: number; of: number }>;
  papersPerYear: { year: number; papers: number }[];
  sensitivity: { name: string; n: number; found: number; retrieved: number }[];
  sensitivityAll: { n: number; found: number; low: number; high: number };
  negatives: { name: string; n: number; strong: number }[];
  blindCheck: { n: number; false: number; same: number; unsure: number; low: number; high: number } | null;
}
