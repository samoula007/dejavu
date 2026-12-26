// Sentences built from the data. Every number comes from the database.
import type { FullMatch, getOverview } from "./db";
import type { Status } from "./types";
import type { Article } from "./types";
import { date, num, plural } from "./words";

type Overview = Awaited<ReturnType<typeof getOverview>>;

export function span(o: Overview): string { const y = o.study.papersPerYear.map((p) => p.year); return `between ${Math.min(...y)} and ${Math.max(...y)}`; }



export const cite = (journal: string, iso: string) => `${journal}, ${date(iso)}`;

/** "a woman of 24", when an article describes exactly one patient. */
export function person(a: Article): string | null {
  const p = a.patients.length === 1 ? a.patients[0]! : null;
  if (!p || p.age === null) return null;
  const child = p.age < 18, who = p.sex === "female" ? (child ? "girl" : "woman") : p.sex === "male" ? (child ? "boy" : "man") : "patient", months = Math.max(1, Math.round(p.age * 12));
  return `a ${who} of ${p.age < 1 ? `${months} month${months > 1 ? "s" : ""}` : Math.floor(p.age)}`;
}
