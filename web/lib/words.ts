// The one place where tiers, statuses and alterations are named and explained.
import type { Alteration, Patient, Status, Tier, Withheld } from "./types.ts";
export const TIER: Record<Tier, { name: string; means: string }> = {
  strong: { name: "Strong", means: "Fine texture agrees across most of the area the two images share." },
  weaker: { name: "Weaker", means: "Some of the shared area agrees, but less of it or less closely." },
  layout: { name: "Shared layout", means: "The template agrees, but more than a quarter of the content on it differs. Often the same printout or chart for different patients." },
};
export const STATUS: Record<Status, { name: string; means: string }> = {
  unreviewed: { name: "Unreviewed", means: "Found by the search." },
  confirmed: { name: "Confirmed", means: "Reviewers judged that both articles show the same image." },
  false_positive: { name: "False positive", means: "Reviewers judged that the images are not the same." },
};
export const CHANGE: Record<Alteration, string> = {
  cropped: "Cropped", rotated: "Rotated", mirrored: "Mirrored", stretched: "Stretched", inverted: "Contrast inverted", none: "No change found",
};
export const num = (n: number) => n.toLocaleString("en-US");
export const pct = (x: number, d = 1) => `${(x * 100).toFixed(d)}%`;
export const plural = (n: number, one: string, many = `${one}s`) => `${num(n)} ${n === 1 ? one : many}`;
export function date(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  if (!y || !m) return iso;
  const opts: Intl.DateTimeFormatOptions = d ? { day: "numeric", month: "long", year: "numeric" } : { month: "long", year: "numeric" };
  return new Date(Date.UTC(y, m - 1, d ?? 1)).toLocaleDateString("en-GB", { ...opts, timeZone: "UTC" });
}
export function gap(months: number | null): string {
  if (months === null) return "Unknown time apart";
  if (months < 1) return "Under 1 month apart";
  if (months < 24) { const m = Math.round(months); return `${m} month${m === 1 ? "" : "s"} apart`; }
  return `${(months / 12).toFixed(1)} years apart`;
}
export function patient(p: Patient): string {
  const age = p.age === null ? null : p.age < 1 ? `${Math.max(1, Math.round(p.age * 12))} months` : `${Math.floor(p.age)} years`;
  return [age, p.sex].filter(Boolean).join(", ") || "Not stated";
}
export const authorsShort = (a: string[]) => (!a.length ? "Authors not listed" : a.length <= 3 ? a.join(", ") : `${a[0]} and ${a.length - 1} others`);
export const WITHHELD: Record<Withheld, string> = { privacy: "Image not shown, to protect the patient’s privacy.", licence: "Image not shown: we could not confirm that its licence allows it. The article is linked below." };
export const imgUrl = (key: string, kind: "full" | "thumb" = "full") => `/images/${kind}/${key}.webp`;
