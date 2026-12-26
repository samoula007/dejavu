"""Deterministic extraction of patient facts and of links between two articles.

Output is a list of facts and textual cues for the reviewer. It never labels a pair as
compatible or incompatible: that judgement belongs to the two human reviewers.
"""
from __future__ import annotations
import datetime as dt
import json, re

WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen".split())}
TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
MALE = r"(?:male|man|boy|gentleman|father|son|husband)"
FEMALE = r"(?:female|woman|girl|lady|mother|daughter|wife|primigravida|multigravida)"
_num = r"(\d{1,3}(?:\.\d)?|(?:(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?|" \
       + "|".join(WORDS) + r"))"
_dash = r"[\s\-\u2010-\u2015\u00a0]*"
AGE = re.compile(rf"\b{_num}{_dash}(year|yr|y|month|week|day)s?{_dash}(?:/{_dash})?(old|o\b|of age)?", re.I)
AGED = re.compile(rf"\bage[d]?(?:\s+of)?\s+{_num}\b(?!\s*%)", re.I)
SHORT = re.compile(r"\b(\d{1,3})\s*[- ]?\s*(?:y/?o\s*)?(M|F)\b(?![\w.])")


def _n(s: str) -> float:
    s = s.lower()
    try:
        return float(s)
    except ValueError:
        p = re.split(r"[- ]", s)
        return float(TENS.get(p[0], WORDS.get(p[0], 0)) + (WORDS.get(p[1], 0) if len(p) > 1 else 0))


def patients(text: str, limit: int = 12) -> list[dict]:
    """Age/sex mentions in reading order: [{age (years), sex, quote}]."""
    out, spans = [], []
    for m in AGE.finditer(text or ""):
        unit = m.group(2).lower()
        around = text[m.end(): m.end() + 70]
        sex = re.match(rf"[\s,\-\u2010-\u2015]*(?:[A-Za-z\-]+[\s,]+){{0,6}}?({MALE}|{FEMALE})\b", around, re.I)
        before = re.search(rf"\b({MALE}|{FEMALE})\b[^.]{{0,25}}$", text[max(0, m.start() - 40): m.start()], re.I)
        if not m.group(3) and not (sex or before):
            continue  # "5 years later", "two weeks" and the like
        age = _n(m.group(1)) / {"y": 1, "m": 12, "w": 52.18, "d": 365.25}[unit[0]]
        s = sex or before
        spans.append((m.start(), age, s and s.group(1), text[max(0, m.start() - 30): m.end() + 60]))
    for m in AGED.finditer(text or ""):
        if text[m.end():m.end() + 3].strip()[:1] in ("-", "\u2013") or re.match(r"\s*(?:to|and over|or)", text[m.end():]):
            continue
        spans.append((m.start(), _n(m.group(1)), None, text[max(0, m.start() - 30): m.end() + 60]))
    for _, age, s, quote in sorted(spans, key=lambda z: z[0]):
        if not 0 <= age <= 115:
            continue
        sx = None if not s else ("male" if re.fullmatch(MALE, s, re.I) else "female")
        if out and abs(out[-1]["age"] - age) < 1e-6 and (sx is None or out[-1]["sex"] in (None, sx)):
            out[-1]["sex"] = out[-1]["sex"] or sx
            continue
        out.append(dict(age=round(age, 2), sex=sx, quote=" ".join(quote.split())))
        if len(out) >= limit:
            break
    if out and out[0]["sex"] is None:
        out[0]["sex"] = pronoun_sex(text)
    return out


def pronoun_sex(text: str) -> str | None:
    h, s = len(re.findall(r"\b(?:he|his|him)\b", text or "", re.I)), len(re.findall(r"\b(?:she|her|hers)\b", text or "", re.I))
    return "male" if h >= 3 and h > 4 * s else "female" if s >= 3 and s > 4 * h else None


ATTRIB = re.compile(r"(reproduced|reprinted|adapted|modified|taken|borrowed)\s+(?:with permission\s+)?(?:from|after)|with permission|"
                    r"courtesy of|previously (?:published|reported|described)|image credit|radiopaedia|case courtesy|"
                    r"originally published|open access (?:article|image)", re.I)


def attribution(caption: str) -> list[str]:
    return [" ".join(caption[max(0, m.start() - 40): m.end() + 60].split()) for m in ATTRIB.finditer(caption or "")]


def laterality(text: str) -> list[str]:
    return sorted({m.lower() for m in re.findall(r"\b(left|right|bilateral)\b", text or "", re.I)})


def _name(a: str) -> str:
    """'Eleftheriadis N' and 'Nikolaos Eleftheriadis' -> 'eleftheriadis n'."""
    a = re.sub(r"[.,]", " ", a).split()
    if len(a) < 2:
        return " ".join(a).lower()
    if a[-1].isupper() and len(a[-1]) <= 3:
        return f"{' '.join(a[:-1])} {a[-1][0]}".lower()
    return f"{a[-1]} {a[0][0]}".lower()


def _date(s) -> tuple[dt.date | None, bool]:
    """(date, precise): a year or year-month is placed mid-period and flagged as not precise."""
    m = re.match(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", str(s or ""))
    if not m:
        return None, False
    y, mo, d = int(m[1]), int(m[2] or 7), int(m[3] or 15)
    try:
        return dt.date(y, mo, d), bool(m[3])
    except ValueError:
        return dt.date(y, 7, 1), False


def order(a: dict, b: dict) -> dict:
    """Publication order. Unknown when dates are equal, missing, or too coarse to separate."""
    (da, pa), (db_, pb) = (_date(r.get("pub_date") or r.get("year")) for r in (a, b))
    if not da or not db_:
        return dict(known=False, months=None)
    gap = abs((da - db_).days)
    slack = 0 if pa and pb else 31 if all(len(str(r.get("pub_date") or "")) >= 7 for r in (a, b)) else 366
    if gap == 0 or gap <= slack and da.year == db_.year:
        return dict(known=False, months=round(gap / 30.4375, 1))
    return dict(known=True, months=round(gap / 30.4375, 1))


def links(a: dict, b: dict) -> dict:
    """Relations between two article rows; `earlier` is by publication date, and by PMCID when dates tie."""
    J = lambda x: json.loads(x) if isinstance(x, str) and x[:1] in "[{" else (x or [])
    A, B = {_name(n) for n in J(a.get("authors"))}, {_name(n) for n in J(b.get("authors"))}
    e, l = sorted((a, b), key=lambda r: (_date(r.get("pub_date") or r.get("year"))[0] or dt.date.max, len(str(r["article_id"])), str(r["article_id"])))
    o = order(a, b)
    keys = {str(e.get(k)).lower() for k in ("doi", "pmid", "article_id") if e.get(k)}
    refs = {str(r).lower() for r in J(l.get("refs"))}
    ca, cb = set(J(a.get("countries"))), set(J(b.get("countries")))
    return dict(earlier=e["article_id"], later=l["article_id"], order_known=o["known"], months_apart=o["months"], shared_authors=sorted((A & B) - {""}),
                authors_known=bool(A and B), later_cites_earlier=bool(keys & refs) if refs else None,
                same_journal=bool(a.get("journal")) and a.get("journal") == b.get("journal"),
                same_country=None if not (ca and cb) else bool(ca & cb),
                years_apart=None if not (a.get("year") and b.get("year")) else abs(int(a["year"]) - int(b["year"])))


EDITION = re.compile(r"\s*\(?\b(?:english|international|spanish|french|german|chinese|portuguese)\s+ed(?:ition|\.)?\)?\s*$", re.I)


def translation(a: dict, b: dict) -> bool:
    """One paper issued twice by its own journal, in another language or in a language edition of the journal."""
    J = lambda x: json.loads(x) if isinstance(x, str) and x[:1] == "[" else (x or [])
    A, B = ({_name(n) for n in J(r.get("authors"))} - {""} for r in (a, b))
    ja, jb = ((r.get("journal") or "").strip() for r in (a, b))
    if not A or not ja or len(A & B) < 0.9 * max(len(A), len(B)) or EDITION.sub("", ja).lower() != EDITION.sub("", jb).lower():
        return False
    la, lb = a.get("lang"), b.get("lang")
    return bool(la and lb and la != lb) or bool(EDITION.search(ja)) != bool(EDITION.search(jb))
