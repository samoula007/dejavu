// Reads the study's final classification (DejaVu_Final.csv) and prepares its notes for readers.
import { parseCsvRows } from "./parse.ts";
import { CATEGORIES, type Category, type Judge, type Kind, type Review, type Verdict } from "./parts.ts";

export class FreezeError extends Error {
  constructor(problems: string[]) { super(`DejaVu_Final.csv has ${problems.length} problem(s):\n- ${problems.slice(0, 20).join("\n- ")}`); }
}
export interface Entry extends Omit<Verdict, "first"> {
  /** Held back: the study asks for a further check, or the reviewer leaves open whether the picture is the same. */
  held: boolean;
  /** The blinded reader's own words, used to find the kind of picture and the patients. */
  text: string;
  /** PMCID of the article the notes call A. */
  a: string;
}
type Raw = Record<string, string>;
const NEEDED = ["id", "final_category", "final_source", "context_review_flag", "previous_reviewer", "human_false_review", "original_AI", "original_AI_summary", "validation_reason", "blind_validation", "credit_and_citation", "limitation", "max_v2_reason", "max_v2_limitations", "third_pass_status", "third_pass_reason", "step1_source", "pmc_A", "pmc_B"];
/** Phrases with which a reviewer leaves open whether the picture itself is the same. */
const OPEN = /(?:image|visual|exact|panel|photograph\w*|field|micrograph\w*)[ -](?:identity|match|equivalence)[^.]{0,60}(?:probabl|likely|uncertain|unresolved|cannot|could not|not (?:be )?(?:confirm|establish|certain)|indetermin|unverif|tentative)|(?:probable|likely|possible|uncertain|tentative|apparent)[^.]{0,20}(?:image|visual|panel)[- ](?:identity|match|reuse|overlap)|Visual identity appears|\b(?:appears?|seems?) to (?:share|use|show|match|depict|reproduce|be|represent|enlarge|crop|derive|come|contain)|\bprobably (?:match|show|share|the same)|\blikely (?:match|show|share|depict)/i;
const HELD = ["Check source", "Check conflicting assignments"];

const sentences = (t: string) => t.replace(/\s+/g, " ").trim().split(/(?<=[.?!])\s+(?=[A-Z“"(])/).filter(Boolean);
/** Words that judge people rather than describe pages, and the reviewers' internal codes. Sentences with them are left out. */
const JUDGING = /\b(fraud\w*|misconduct|plagiar\w*|misrepresent\w*|mislead\w*|dishonest\w*|falsif\w*|decept\w*|decei\w*|undisclosed|unattributed|uncredited|without (?:any |figure |image )?(?:credit|acknowledg\w*)|duplicate (?:reporting|publication)|no (?:figure |image )?credit(?=[;.,]| or)|suspicious|improper\w*|copied|stole\w*|conceal\w*|intent\w*)\b/i;
const CODES = /\b(R[0-4]|[AP][0-5]|E[12]|P\d{4}|[Pp]ackets?|[Cc]ategory \d|[Ii]mage check|[Ii]mage match|physician|adjudicat\w*|protocol|XML|disclosed reuse|unclear)\b/;
const readable = (t: string) => sentences(t).filter((s) => !JUDGING.test(s) && !CODES.test(s)).join(" ");
const UNSURE = /probabl|likely|uncertain|unresolved|cannot|not (?:be )?(?:confirm|establish)|indetermin|possibl|unverif|differ|conflict|discrepan/i;

/** "Different descriptions" says the most about an article, so it is published only once a person has made or checked the call. */
export const needsPerson = (e: Pick<Entry, "category" | "judge">) => e.category === "r4" && e.judge === "astra";

export function toEntry(r: Raw): Entry {
  const category = CATEGORIES[Number(r.final_category) - 1]!, blind = r.blind_validation !== "8" ? r.validation_reason! : "";
  let by: string | null = "Astra", note = "", credit = "", caveat = "";
  if (r.max_v2_reason) { note = readable(r.max_v2_reason); caveat = readable(r.max_v2_limitations ?? ""); }
  else if (blind) { note = readable(blind); credit = readable(r.credit_and_citation ?? ""); caveat = sentences(readable(r.limitation ?? "")).filter((s) => UNSURE.test(s)).join(" "); }
  else if (r.third_pass_reason) note = readable(r.third_pass_reason);
  if (!note) by = null;
  const source = r.final_source ?? "", judge: Judge = source.startsWith("AA image confirmation") ? "both" : source === "AA Step 1" || source === "AA false match" || (source.startsWith("Unchanged") && r.previous_reviewer === "AA") ? "human" : "astra";
  return { category, judge, by, note, credit, caveat, held: HELD.includes(r.context_review_flag ?? "") || OPEN.test(`${note} ${caveat}`), text: r.validation_reason ?? "", a: r.pmc_A ?? "" };
}

export function parseFreeze(src: string, known: Set<string>): { entries: Map<string, Entry>; review: Review } {
  const [head, ...rows] = parseCsvRows(src.replace(/^\uFEFF/, "")), names = head?.cells ?? [], problems: string[] = [], entries = new Map<string, Entry>(), all: Raw[] = [];
  const missing = NEEDED.filter((n) => !names.includes(n));
  if (missing.length) throw new FreezeError([`missing column(s): ${missing.join(", ")}`]);
  for (const { cells, line } of rows) {
    if (cells.length !== names.length) { problems.push(`line ${line}: ${cells.length} cells instead of ${names.length}`); continue; }
    const r = Object.fromEntries(names.map((n, i) => [n, cells[i]!.trim()])) as Raw, id = r.id!;
    if (!known.has(id)) problems.push(`line ${line}: unknown match "${id}"`);
    else if (entries.has(id)) problems.push(`line ${line}: match ${id} appears twice`);
    else if (!/^[1-8]$/.test(r.final_category!)) problems.push(`line ${line}: unknown category "${r.final_category}"`);
    else { entries.set(id, toEntry(r)); all.push(r); }
  }
  if (problems.length) throw new FreezeError(problems);
  const n = (f: (r: Raw) => boolean) => all.filter(f).length, byEye = n((r) => r.previous_reviewer === "AA" || r.human_false_review !== "");
  return { entries, review: {
    pairs: all.length, articlePairs: new Set(all.map((r) => [r.pmc_A, r.pmc_B].sort().join())).size, byEye, share: byEye / Math.max(1, all.length),
    first: n((r) => r.previous_reviewer === "AA"), blind: n((r) => r.validation_reason !== ""), attribution: n((r) => r.third_pass_status === "assessed"),
    maximum: n((r) => r.step1_source === "Astra Max"), settled: n((r) => r.step1_source === "AA Step 1"),
    recheck: n((r) => r.human_false_review !== ""), recovered: n((r) => r.human_false_review !== "" && r.final_category !== "8"), frozenOn: "",
  } };
}

const WORDS: [Kind, RegExp][] = [
  ["histology", /histolog|h ?& ?e\b|ha?ematoxylin|\bstain|micrograph|photomicro|immunohisto|cytolog|\bsmear|\bnuclei\b|\bnuclear clusters?|glomerul|stroma/g],
  ["ct", /\b(?:cb)?ct\b|computed tomograph/g], ["mri", /\bmri?\b|magnetic resonance|t[12][- ]?(?:weighted|w)|\bflair\b/g], ["xray", /x-?rays?\b|radiograph|roentgen|panoramic film/g],
  ["ultrasound", /ultraso|sonogra|sonographic|echocardiogra|doppler/g], ["endoscopy", /endoscop|colonoscop|bronchoscop|gastroscop|cystoscop|laparoscop|arthroscop|thoracoscop/g],
  ["angiography", /angiogra(?!phic ct)|fluoroscop|venogra|cholangiogra/g], ["nuclear", /\bpet\b|scintigra|bone scan|\bspect\b/g], ["eye", /\bfundus|\boct\b|slit[- ]lamp|\bretina/g],
  ["photo", /photograph|intraoperative (?:image|view|picture)|gross (?:specimen|appearance)|clinical (?:image|picture|appearance)/g], ["ecg", /\becg\b|\bekg\b|electrocardio/g],
];
/** The note names the picture best; the captions are asked only when it does not. A tie leaves the kind open. */
export function kindOf(note: string, captions: string): Kind | null {
  for (const t of [note, captions]) {
    const n = WORDS.map(([k, re]) => [k, (t.toLowerCase().match(re) ?? []).length] as const).filter(([, c]) => c).sort((a, b) => b[1] - a[1]);
    if (n.length && (n.length === 1 || n[0]![1] > n[1]![1])) return n[0]![0];
  }
  return null;
}

const LABEL = /(?:\b(?:[Pp]anels?|[Ff]igs?\.?|[Ff]igures?|[Cc]ases?|[Ll]abels?) (?:\d*[A-Z],? )*(?:\d*[A-Z],? )(?:and|or|to)|\b(?:[Pp]anels?|[Ff]igs?\.?|[Ff]igures?|[Cc]ases?|[Tt]ables?|[Ii]mages?|[Tt]ypes?|[Ll]abel(?:s|led|ed)?|[Hh]epatitis|[Vv]itamin|[Ii]nfluenza|[Gg]roups?|[Gg]rade|Stanford|[Cc]yclin|[Cc]lass|[Ll]etters?|[Mm]arked)|[A-Z],?|[–-]|&) ?$/;
/** Gives the notes' "A" and "B" the names of the first authors, leaving panel letters, "hepatitis B" and the word "A" alone. */
export function withNames(text: string, a: string, b: string): string {
  const swap = (t: string, letter: "A" | "B", name: string, follows: RegExp) =>
    t.replace(new RegExp(`(^|[\\s(“])${letter}(?=$|[\\s,.;:)’'])`, "g"), (whole, lead: string, at: number) => {
      const before = t.slice(0, at + lead.length), after = t.slice(at + whole.length);
      return (LABEL.test(before) && !/^ (?:Figs?|Figures?)\b/.test(after)) || !follows.test(after) ? whole : lead + (/(^|[.?!] )$/.test(before) ? name[0]!.toUpperCase() + name.slice(1) : name);
    });
  const months = "January|February|March|April|May|June|July|August|September|October|November|December";
  const first = swap(text, "A", a, new RegExp(`^(?:$|[,.;:)’']| \\(| Figs?\\b| Figures?\\b| (?:is|was|has|had|does|did|and|by|in|from|as|on|at|for|or|but|also|only|then|age[ds]?|explicitly|directly|expressly|authors?|appeared|published|preceded|reference|Case|${months})\\b| (?!previous|various|serious)[a-z]{3,}(?<!ou|s|i)s\\b)`));
  return swap(first, "B", b, /^(?!-| ?(?:cells?|lymph\w*|virus|symptoms|mode|lines?|scan)\b)(?:$|[\s,.;:)’'])/);
}
/** "Reuses" says more about people than "prints" does. */
export const plainVerbs = (t: string) => t.replace(/\breuses\b/g, "prints").replace(/\b(is|are|was|were) reused\b/g, "$1 printed again").replace(/\breused\b/g, "printed again");
