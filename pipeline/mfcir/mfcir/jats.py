"""Parse JATS full-text XML (PMC / Europe PMC)."""
from __future__ import annotations
import re
from pathlib import PurePosixPath
from lxml import etree

XL = "{http://www.w3.org/1999/xlink}href"


_C = """Afghanistan|Albania|Algeria|Argentina|Armenia|Australia|Austria|Azerbaijan|Bahrain|Bangladesh|Belarus|Belgium|Benin|Bhutan|Bolivia|Bosnia and Herzegovina|Botswana|Brazil|Brunei|Bulgaria|Burkina Faso|Burundi|Cambodia|Cameroon|Canada|Chad|Chile|China|Colombia|Congo|Costa Rica|Croatia|Cuba|Cyprus|Czech Republic|Czechia|Denmark|Dominican Republic|Ecuador|Egypt|El Salvador|Eritrea|Estonia|Ethiopia|Finland|France|Gabon|Gambia|Georgia|Germany|Ghana|Greece|Guatemala|Guinea|Haiti|Honduras|Hong Kong|Hungary|Iceland|India|Indonesia|Iran|Iraq|Ireland|Israel|Italy|Ivory Coast|Jamaica|Japan|Jordan|Kazakhstan|Kenya|Kosovo|Kuwait|Kyrgyzstan|Laos|Latvia|Lebanon|Libya|Lithuania|Luxembourg|Macau|Madagascar|Malawi|Malaysia|Mali|Malta|Mauritania|Mauritius|Mexico|Moldova|Mongolia|Montenegro|Morocco|Mozambique|Myanmar|Namibia|Nepal|Netherlands|New Zealand|Nicaragua|Niger|Nigeria|North Macedonia|Norway|Oman|Pakistan|Palestine|Panama|Papua New Guinea|Paraguay|Peru|Philippines|Poland|Portugal|Puerto Rico|Qatar|Romania|Russia|Rwanda|Saudi Arabia|Senegal|Serbia|Sierra Leone|Singapore|Slovakia|Slovenia|Somalia|South Africa|South Korea|South Sudan|Spain|Sri Lanka|Sudan|Sweden|Switzerland|Syria|Taiwan|Tajikistan|Tanzania|Thailand|Togo|Trinidad and Tobago|Tunisia|Turkey|Uganda|Ukraine|United Arab Emirates|United Kingdom|United States|Uruguay|Uzbekistan|Venezuela|Vietnam|Yemen|Zambia|Zimbabwe"""
COUNTRY = {c.lower(): c for c in _C.split("|")} | {
    "usa": "United States", "us": "United States", "united states of america": "United States", "uk": "United Kingdom",
    "england": "United Kingdom", "scotland": "United Kingdom", "wales": "United Kingdom", "northern ireland": "United Kingdom",
    "korea": "South Korea", "republic of korea": "South Korea", "p r china": "China", "pr china": "China",
    "people's republic of china": "China", "türkiye": "Turkey", "turkiye": "Turkey", "viet nam": "Vietnam", "uae": "United Arab Emirates",
    "russian federation": "Russia", "the netherlands": "Netherlands", "syrian arab republic": "Syria", "ksa": "Saudi Arabia",
    "kingdom of saudi arabia": "Saudi Arabia", "islamic republic of iran": "Iran", "czech republic": "Czechia"}


def country(aff: str) -> str | None:
    """Country named at the end of an affiliation string (None when not recognised)."""
    a = re.sub(r"\S+@\S+|\bgrid\.\S+|[.;()]", " ", (aff or "").replace("\u2019", "'"))
    for seg in reversed(re.split(r",", a)):
        k = re.sub(r"[\d\s]+", " ", seg).strip().lower()
        if k in COUNTRY:
            return COUNTRY[k]
    return None


def _t(e) -> str:
    if e is None:
        return ""
    return re.sub(r"\s+", " ", "".join(e.itertext())).strip()


def _drop(e, tags):
    for x in e.xpath("|".join(f".//{t}" for t in tags)):
        p = x.getparent()
        if x.tail:
            q = x.getprevious()
            if q is not None:
                q.tail = (q.tail or "") + x.tail
            else:
                p.text = (p.text or "") + x.tail
        p.remove(x)


def parse(xml: bytes) -> dict:
    root = etree.fromstring(xml, etree.XMLParser(recover=True, huge_tree=True, resolve_entities=False, no_network=True))
    if root is None:
        raise ValueError("empty XML")
    local = lambda e: e.tag.rsplit("}", 1)[-1].rsplit(":", 1)[-1] if isinstance(e.tag, str) else ""      # some files hold names such as data:data, which QName refuses
    art = root if local(root) == "article" else next((e for e in root.iter() if local(e) == "article"), None)
    if art is None:
        raise ValueError("no article element")
    for e in art.iter():  # ignore namespaces on element names
        if isinstance(e.tag, str) and "}" in e.tag:
            e.tag = local(e)
    m = art.find(".//article-meta")
    ids = {i.get("pub-id-type"): _t(i) for i in m.findall("article-id")} if m is not None else {}
    dates = []
    for d in (m.findall("pub-date") if m is not None else []):
        y = _t(d.find("year"))
        if y.isdigit():  # keep the stated precision: a bare year must not turn into 1 January
            mo, dy = _t(d.find("month")), _t(d.find("day"))
            dates.append("-".join([y] + ([mo.zfill(2)] + ([dy.zfill(2)] if dy.isdigit() else []) if mo.isdigit() else [])))
    rec = m.find(".//history/date[@date-type='received']") if m is not None else None
    authors = []
    for c in art.xpath(".//article-meta//contrib[@contrib-type='author'] | "
                       ".//article-meta//contrib-group[@content-type='author' or @content-type='authors']/contrib[not(@contrib-type)] | "
                       ".//article-meta/contrib-group[not(@content-type)]/contrib[not(@contrib-type)]"):
        n = c.find(".//name")
        if n is not None:
            authors.append(f"{_t(n.find('given-names'))} {_t(n.find('surname'))}".strip())
    affs = [_t(a) for a in art.xpath(".//article-meta//aff")]
    countries = sorted(c for c in {country(_t(c)) for c in art.xpath(".//article-meta//aff//country")}
                       | {country(a) for a in affs} if c)
    refs = [_t(i) for i in art.xpath(".//ref-list//pub-id[@pub-id-type='doi' or @pub-id-type='pmid' or @pub-id-type='pmcid' or @pub-id-type='pmc']")]
    refs += [x.get(XL) for x in art.xpath(".//ref-list//ext-link[@ext-link-type='doi' or @ext-link-type='pmid' or @ext-link-type='pmcid']") if x.get(XL)]
    refs = list(dict.fromkeys(refs))
    figs = []
    for i, f in enumerate(art.xpath(".//fig")):
        if f.xpath("ancestor::sub-article|ancestor::response"):
            continue
        g = [x.get(XL) for x in f.xpath(".//graphic|.//inline-graphic") if x.get(XL)]
        if g:
            figs.append(dict(label=_t(f.find("label")), caption=_t(f.find("caption")), files=list(dict.fromkeys(g))))
    lic = art.find(".//article-meta//license")
    lic_s = ""
    if lic is not None:
        s = (lic.get(XL) or "") + " " + " ".join(x.get(XL) or "" for x in lic.iter() if isinstance(x.tag, str)) + " " + _t(lic)
        k = re.search(r"creativecommons\.org/(?:licenses/([a-z\-]+)|publicdomain/(zero))", s)
        if k:
            lic_s = ("cc " + k.group(1)) if k.group(1) else "cc0"
        elif re.search(r"creative commons", s, re.I):
            low = s.lower().replace("-", "")
            lic_s = "cc by" + "".join(c for c, w in (("-nc", "noncommercial"), ("-sa", "sharealike"), ("-nd", "noderiv")) if w in low)
        else:
            lic_s = lic.get("license-type") or "other"
    abstract = " ".join(_t(a) for a in art.xpath(".//article-meta/abstract[not(@abstract-type='graphical')]"))
    body = art.find("body")
    secs = []
    if body is not None:
        _drop(body, ["fig", "table-wrap", "disp-formula"])
        loose = " ".join(_t(x) for x in body if isinstance(x.tag, str) and x.tag != "sec")
        if loose:
            secs.append(("", loose))
        secs += [(_t(x.find("title")), _t(x)) for x in body.findall("sec")]
    case = " ".join(t for h, t in secs if re.search(r"case|patient|clinical (?:history|finding|summary)|presentation", h, re.I))
    rel = [r.get("related-article-type") for r in art.xpath(".//article-meta/related-article")]
    j = art.find(".//journal-title")
    return dict(ids=ids, title=_t(art.find(".//article-meta//article-title")), journal=_t(j), type=art.get("article-type"),
                pub_date=min(dates, key=lambda x: (-len(x), x)) if dates else None, received=None if rec is None else "-".join(
                    _t(rec.find(k)).zfill(2) for k in ("year", "month", "day") if _t(rec.find(k))),
                authors=authors, affiliations=affs, countries=countries, refs=refs, figures=figs, license=lic_s,
                lang=(art.get("{http://www.w3.org/XML/1998/namespace}lang") or "")[:2].lower(), abstract=abstract, case_text=case, body=" ".join(t for _, t in secs), related=rel)


def stem(name: str) -> str:
    """File name without folder or image extension (figure links often omit the extension)."""
    n = PurePosixPath(name).name
    return re.sub(r"\.(jpe?g|png|webp|gif|tiff?|bmp)$", "", n, flags=re.I).lower()
