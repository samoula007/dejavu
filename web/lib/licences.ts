// Licences and printed credits, as PubMed Central records them.
export interface Rights { url: string | null; /** Credits or licences printed with a figure, by its label. */ figures?: Record<string, string> }

const plain = (x: string) => x.replace(/<[^>]+>/g, " ").replace(/&#x([0-9a-f]+);/gi, (_, h: string) => String.fromCodePoint(parseInt(h, 16))).replace(/&#(\d+);/g, (_, d: string) => String.fromCodePoint(Number(d)))
  .replaceAll("&lt;", "<").replaceAll("&gt;", ">").replaceAll("&quot;", "\"").replaceAll("&amp;", "&").replace(/\s+/g, " ").replace(/ ([.,;:)])/g, "$1").trim();

/** The address of one Creative Commons licence, in its usual form, or null. */
export function licenceUrl(text: string): string | null {
  const m = /creativecommons\.org\/(?:licen[sc]es\/(by(?:-nc)?(?:-nd|-sa)?)\/(\d\.\d)|(publicdomain)\/(zero|mark)\/(\d\.\d))/i.exec(text);
  if (!m) {
    // Some journals name the licence and its version without giving the address.
    const t = /\bAttribution([- ]Non-?Commercial)?([- ]No-?Deriv\w*|[- ]Share-?Alike)? (\d\.\d)/i.exec(text);
    return t ? `https://creativecommons.org/licenses/by${t[1] ? "-nc" : ""}${t[2] ? (/deriv/i.test(t[2]) ? "-nd" : "-sa") : ""}/${t[3]}/` : null;
  }
  return (m[3] ? `https://creativecommons.org/publicdomain/${m[4]!.toLowerCase()}/${m[5]}/` : `https://creativecommons.org/licenses/${m[1]!.toLowerCase()}/${m[2]}/`);
}
/** "CC BY-NC 4.0" from the address. */
export function licenceName(url: string): string {
  const [, kind, name, version] = /org\/(licenses|publicdomain)\/([a-z-]+)\/([\d.]+)/.exec(url)!;
  return kind === "licenses" ? `CC ${name!.toUpperCase()} ${version}` : name === "zero" ? `CC0 ${version}` : "Public domain";
}

const PATIENT = /\b(?:patients?|parents?|guardians?|family|famil\w+|consent\w*|mother|father|son|daughter|next of kin)\b/i;
const CREDIT = /\b(?:reproduced|reprinted|republished|adapted|modified|reused|borrowed)\b[^.]{0,40}\b(?:from|with (?:the )?(?:kind )?permission|by permission|under)\b|\bcourtesy\b|\bwith (?:the )?(?:kind )?permission\b|\bpermission (?:of|from|to)\b|\b(?:image|photo|figure|picture) credit|\bcopyright\b|©|\bpreviously published\b/i;
const TAKEN = /\b[Tt]aken from (?:[A-Z]\w+ (?:et al|and)|\[)/;
/** Abbreviations whose full stop does not end a sentence. */
const ABBREVIATED = /(?:\b(?:Drs?|Prof|Mr|Mrs|Ms|al|Ref|Refs|Figs?|No|vol|pp|[A-Z])\.)$/;
function sentences(t: string): string[] {
  const out: string[] = [];
  // Captions often run together where a legend begins: "adenocarcinoma.Permission was taken".
  for (const s of t.replace(/([a-z)])\.(?=[A-Z][a-z])/g, "$1. ").replace(/\s+/g, " ").trim().split(/(?<=[.?!)\]])\s+(?=[A-Z“"(©[])/)) {
    if (out.length && (ABBREVIATED.test(out.at(-1)!) || !/[.?!]\)?$/.test(out.at(-1)!))) out[out.length - 1] += ` ${s}`; else out.push(s);
  }
  return out;
}
/** The sentences of a caption that say where a picture comes from or who owns it. Consent given by a patient is not a credit. */
export function creditIn(caption: string): string {
  return sentences(caption).filter((s) => (CREDIT.test(s) || TAKEN.test(s)) && !PATIENT.test(s.replace(/\bcase\b/gi, ""))).join(" ").trim();
}
/** The credit names another owner or a permission, and no open licence: the licence of the article may not cover the picture. */
export const restricted = (credit: string) => /permission|autorizaci|copyright|©|all rights reserved/i.test(credit) && !/creative commons|\bCC[ -]BY|open[- ]access/i.test(credit);
export const noDerivatives = (a: { license: string; licenseUrl?: string | null }, credit = "") => /-nd\b/i.test(a.licenseUrl ?? a.license) || /\bBY(?:[-‐ ]NC)?[-‐ ]ND\b|NoDeriv/i.test(credit);
/** Neither an address nor a named Creative Commons licence. */
export const unclear = (a: { license: string; licenseUrl?: string | null }) => !a.licenseUrl && !/^CC/.test(a.license);
const label = (t: string) => t.toLowerCase().replace(/fig(?:ures?|uras?|s)?\.?/g, "").replace(/[^a-z0-9]/g, "");
export const figureCredit = (r: Rights | undefined, name: string) => r?.figures?.[label(name)] ?? "";

export function readRights(xml: string): Rights {
  const front = xml.split(/<body[ >]/)[0]!, permissions = [...front.matchAll(/<permissions>.*?<\/permissions>/gs)].map((m) => m[0]).join(" ");
  const figures: Record<string, string> = {};
  for (const [f] of xml.matchAll(/<fig [^>]*>.*?<\/fig>/gs)) {
    const name = label(plain(/<label>(.*?)<\/label>/s.exec(f)?.[1] ?? ""));
    const own = [...f.matchAll(/<(attrib|permissions|copyright-statement)[ >].*?<\/\1>/gs)].map((m) => plain(m[0])).filter((t) => t && !PATIENT.test(t));
    if (name && own.length) figures[name] = [...new Set(own)].join(" ");
  }
  return { url: licenceUrl(permissions) ?? licenceUrl(plain(permissions)), ...(Object.keys(figures).length ? { figures } : {}) };
}
