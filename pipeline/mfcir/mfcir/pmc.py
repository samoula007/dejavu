"""Contemporary cohort: Europe PMC for the sampling frame, the PMC Cloud Service for files.

NCBI retired the PMC FTP packages and the OA web service in August 2026. Article files now
live in the public bucket pmc-oa-opendata under PMCID.version/.
"""
from __future__ import annotations
import itertools, calendar, datetime as dt, hashlib, json, random, re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path, PurePosixPath
from lxml import etree
from tqdm import tqdm
from . import context, db, imgio, jats, net
from .config import logger

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
S3 = "https://pmc-oa-opendata.s3.amazonaws.com"
QUERY = 'PUB_TYPE:"Case Reports" AND OPEN_ACCESS:y AND FIRST_PDATE:[{a} TO {b}] NOT PUB_TYPE:"Retracted Publication"'
RETRACTED = 'PUB_TYPE:"Case Reports" AND PUB_TYPE:"Retracted Publication"'


def frame(cfg, start: str, end: str) -> dict:
    """Enumerate every open-access case report in the period, month by month. Resumable."""
    con, log = db.connect(cfg), logger(cfg, "frame")
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    months = []
    while (y, m) <= (ey, em):
        months.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    bar = tqdm(months, desc="frame", unit="month")
    for y, m in bar:
        key = f"frame:{y}-{m:02d}"
        done = db.get_meta(con, key)
        if done and done["complete"]:
            continue
        q = QUERY.format(a=f"{y}-{m:02d}-01", b=f"{y}-{m:02d}-{calendar.monthrange(y, m)[1]}")
        cur, got, hit = "*", 0, None
        while True:
            r = net.get(f"{EPMC}/search", dict(query=q, format="json", resultType="lite", pageSize=1000, cursorMark=cur)).json()
            hit = r["hitCount"]
            res = r["resultList"]["result"]
            with con:
                con.executemany("INSERT OR REPLACE INTO frame VALUES(?,?,?,?,?,?,?,?)", [
                    (x["pmcid"], x.get("pmid"), (x.get("doi") or "").lower() or None, x.get("title"), x.get("authorString"),
                     x.get("journalTitle"), y, x.get("firstPublicationDate")) for x in res if x.get("pmcid")])
            got += len(res)
            nxt = r.get("nextCursorMark")
            if not res or not nxt or nxt == cur or got >= hit:
                break
            cur = nxt
        db.set_meta(con, key, dict(hits=hit, retrieved=got, complete=got >= hit and (y, m) < (dt.date.today().year, dt.date.today().month),
                                   queried=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), query=q))
        bar.set_postfix(month=f"{y}-{m:02d}", n=got)
    n = {r[0]: r[1] for r in con.execute("SELECT year, count(*) FROM frame GROUP BY year ORDER BY year")}
    log.info("sampling frame, articles per year: %s", n)
    return n


def retractions(cfg) -> int:
    """Refresh the list of retracted case reports and flag them wherever they entered the corpus."""
    con, log, cur, rows = db.connect(cfg), logger(cfg, "retractions"), "*", []
    while True:
        r = net.get(f"{EPMC}/search", dict(query=RETRACTED, format="json", resultType="lite", pageSize=1000, cursorMark=cur)).json()
        res = r["resultList"]["result"]
        rows += [(x.get("pmcid"), x.get("pmid"), (x.get("doi") or "").lower() or None) for x in res]
        if not res or r.get("nextCursorMark") in (None, cur) or len(rows) >= r["hitCount"]:
            break
        cur = r["nextCursorMark"]
    with con:
        con.execute("DELETE FROM retracted")
        con.executemany("INSERT OR IGNORE INTO retracted VALUES(?,?,?)", rows)
        con.execute("UPDATE articles SET is_retracted=1 WHERE article_id IN(SELECT pmcid FROM retracted WHERE pmcid IS NOT NULL) "
                    "OR pmid IN(SELECT pmid FROM retracted WHERE pmid IS NOT NULL) OR lower(doi) IN(SELECT doi FROM retracted WHERE doi IS NOT NULL)")
    n = con.execute("SELECT count(*) FROM articles WHERE is_retracted=1").fetchone()[0]
    db.set_meta(con, "retractions", dict(listed=len(rows), in_corpus=n, checked=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")))
    log.info("retractions: %d case reports listed as retracted, %d of them in this corpus", len(rows), n)
    return n


def linked_pairs(rows, max_papers=40):
    """Article pairs sharing at least two author names (very frequent names are ignored)."""
    by = defaultdict(list)
    for pmcid, authors in rows:
        for a in {x.strip().rstrip(".").lower() for x in (authors or "").split(",") if len(x.strip()) > 3}:
            by[a].append(pmcid)
    cnt = defaultdict(int)
    for L in by.values():
        if 2 <= len(L) <= max_papers:
            L = sorted(L)
            for i in range(len(L)):
                for j in range(i + 1, len(L)):
                    cnt[(L[i], L[j])] += 1
    return [p for p, c in cnt.items() if c >= 2]


def earlier(folder) -> set:
    """Articles downloaded by an earlier pilot, so that a fresh sample is really fresh. Read-only."""
    d = Path(folder).expanduser() / "data" / "originals"
    if not d.is_dir():
        raise SystemExit(f"No data/originals in {folder}")
    return {x.name for x in d.iterdir() if x.is_dir() and x.name.startswith("PMC")}


def census(cfg) -> dict:
    """Take every listed article: the index period and its look-back. Drawn once, so the denominator is fixed."""
    con, log, s = db.connect(cfg), logger(cfg, "sample"), cfg["study"]
    done = db.get_meta(con, "census")
    if done:
        log.info("article list already fixed: %s", done)
        return done
    keep = "WHERE pmcid NOT IN(SELECT pmcid FROM retracted WHERE pmcid IS NOT NULL)" if s["exclude_retracted"] else ""
    with con:
        con.execute(f"""INSERT INTO articles(article_id,pmid,doi,title,journal,year,pub_date,source,arm,status)
                        SELECT pmcid,pmid,doi,title,journal,year,pub_date,'pmc','census','pending' FROM frame {keep}
                        ON CONFLICT(article_id) DO NOTHING""")
    a, b = s["index_start"], s["index_end"]
    n, i = con.execute("SELECT count(*), sum(substr(pub_date,1,7) BETWEEN ? AND ?) FROM articles", (a, b)).fetchone()
    done = dict(articles=n, index=i, look_back=n - (i or 0), fixed=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    db.set_meta(con, "census", done)
    log.info("article list fixed: %s", done)
    return done


def sample(cfg, per_year: int, linked: int, exclude: str | None = None) -> dict:
    """Arm 'random': equal random sample per index year.
    Arm 'linked': an index article plus an earlier one within the look-back that shares two or more authors."""
    con, log = db.connect(cfg), logger(cfg, "sample")
    s = cfg["study"]
    want = dict(per_year=per_year, linked=linked, seed=cfg["seed"], study=s)
    done = db.get_meta(con, "sample")
    if done and done["request"] == want:   # the current month keeps growing, so never redraw silently
        log.info("sample already drawn: %s", done["result"])
        return done["result"]
    rng = random.Random(cfg["seed"])
    pick = {}
    gone = {r[0] for r in con.execute("SELECT pmcid FROM retracted WHERE pmcid IS NOT NULL")} if s["exclude_retracted"] else set()
    if exclude:
        old = earlier(exclude)
        gone |= old
        log.info("sample: %d articles of the earlier pilot are left out", len(old))
    for y in range(int(s["index_start"][:4]), int(s["index_end"][:4]) + 1):
        ids = [r[0] for r in con.execute("SELECT pmcid FROM frame WHERE year=? AND substr(pub_date,1,7) BETWEEN ? AND ? ORDER BY pmcid",
                                         (y, s["index_start"], s["index_end"])) if r[0] not in gone]
        for p in rng.sample(ids, min(per_year, len(ids))):
            pick[p] = "random"
    if linked:
        day = {r[0]: r[1] for r in con.execute("SELECT pmcid, pub_date FROM frame")}

        def ok(p):
            o = context.order(*(dict(pub_date=day[x]) for x in p))
            later = max(day[p[0]] or "", day[p[1]] or "")[:7]
            return (o["months"] is not None and o["months"] <= s["lookback_months"] and s["index_start"] <= later <= s["index_end"]
                    and not gone & set(p))
        pairs = sorted(p for p in linked_pairs(con.execute("SELECT pmcid, authors FROM frame ORDER BY pmcid")) if ok(p))
        db.set_meta(con, "linked_pairs_in_frame", len(pairs))
        rng.shuffle(pairs)
        n = 0
        for a, b in pairs:
            if n >= linked:
                break
            for p in (a, b):
                if p not in pick:
                    pick[p] = "linked"
                    n += 1
    with con:
        for p, arm in pick.items():
            f = con.execute("SELECT * FROM frame WHERE pmcid=?", (p,)).fetchone()
            con.execute("INSERT INTO articles(article_id,pmid,doi,title,journal,year,pub_date,source,arm,status) "
                        "VALUES(?,?,?,?,?,?,?,'pmc',?,'pending') ON CONFLICT(article_id) DO NOTHING",
                        (p, f["pmid"], f["doi"], f["title"], f["journal"], f["year"], f["pub_date"], arm))
    st = {a: sum(v == a for v in pick.values()) for a in ("random", "linked")}
    db.set_meta(con, "sample", dict(request=want, result=st))
    log.info("sample: %s", st)
    return st


def listing(pmcid: str) -> list[dict]:
    """Objects of every version of one article."""
    out, tok = [], None
    while True:
        p = {"list-type": "2", "prefix": f"{pmcid}."}
        if tok:
            p["continuation-token"] = tok
        root = etree.fromstring(net.get(S3 + "/", p).content)
        T = lambda e, k: e.findtext("{*}" + k)
        for c in root.findall("{*}Contents"):
            out.append(dict(key=T(c, "Key"), size=int(T(c, "Size")), etag=(T(c, "ETag") or "").strip('"')))
        if T(root, "IsTruncated") != "true":
            return out
        tok = T(root, "NextContinuationToken")


def choose_version(objs: list[dict]) -> tuple[str, list[dict]] | None:
    """Newest-numbered version that has XML, preferring versions that still have images."""
    v = defaultdict(list)
    for o in objs:
        v[o["key"].split("/")[0]].append(o)
    ok = [(any(PurePosixPath(o["key"]).suffix.lower() in imgio.EXTS for o in L), int(k.rsplit(".", 1)[1]), k)
          for k, L in v.items() if any(o["key"].endswith(".xml") for o in L)]
    if not ok:
        return None
    k = max(ok)[2]
    return k, v[k]


def _get(o, dest: Path):
    md5 = o["etag"] if re.fullmatch(r"[0-9a-f]{32}", o["etag"]) else None  # multipart ETags are not MD5
    return net.download(f"{S3}/{o['key']}", dest, o["size"], md5)


def fetch_one(pmcid: str, root: Path) -> dict:
    pick = choose_version(listing(pmcid))
    if not pick:
        return dict(status="not_in_bucket")
    ver, objs = pick
    d = root / pmcid
    xo = max((o for o in objs if o["key"].endswith(".xml")), key=lambda o: o["key"].endswith(f"/{ver}.xml"))      # the article itself, not a supplementary XML file
    x = jats.parse(_get(xo, d / PurePosixPath(xo["key"]).name).read_bytes())
    meta = {}
    jo = next((o for o in objs if o["key"].endswith(f"{ver}.json")), None)
    if jo:
        try:
            meta = json.loads(_get(jo, d / PurePosixPath(jo["key"]).name).read_bytes())
        except ValueError:
            pass
    media = defaultdict(list)
    for o in objs:
        if PurePosixPath(o["key"]).suffix.lower() in imgio.EXTS:
            media[jats.stem(o["key"])].append(o)
    figs, missing = [], 0
    for i, f in enumerate(x["figures"]):
        for h in f["files"]:
            c = media.get(jats.stem(h))
            if not c:
                missing += 1
                continue
            o = max(c, key=lambda z: z["size"])   # full-size file rather than a thumbnail
            p = _get(o, d / PurePosixPath(o["key"]).name)
            figs.append(dict(figure_id=f"{pmcid}_{i}_{jats.stem(h)}"[:180], path=str(p), label=f["label"], caption=f["caption"]))
    retr = bool(meta.get("is_retracted")) in (True,) and str(meta.get("is_retracted")).lower() not in ("no", "false")
    status = "ok" if figs else ("no_images_in_bucket" if x["figures"] else "no_figures")
    return dict(status=status, version=ver, x=x, figs=figs, missing=missing, retracted=retr,
                n_media=sum(len(v) for v in media.values()), license=meta.get("license_code"))


def store(con, pmcid, r):
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    if "x" not in r:
        con.execute("UPDATE articles SET status=?, note=?, fetched_at=? WHERE article_id=?", (r["status"], r.get("note"), now, pmcid))
        return
    x = r["x"]
    text = " ".join([x["title"], x["abstract"], x["case_text"] or x["body"]])
    pts = context.patients(text)
    notes = [f"version {r['version']}", f"article-type {x['type']}"]
    if r["missing"]:
        notes.append(f"{r['missing']} figure files absent")
    if not pts:
        notes.append("no patient age found")
    row = dict(article_id=pmcid, authors=x["authors"], affiliations=x["affiliations"], countries=x["countries"],
               license=r["license"] or x["license"], abstract=x["abstract"], body=x["body"][:60000], refs=x["refs"], source="pmc",
               is_retracted=int(r["retracted"]), n_media=r["n_media"], status=r["status"], note="; ".join(notes), fetched_at=now)
    if x.get("lang"):
        row["lang"] = x["lang"]
    if x["pub_date"]:
        old = con.execute("SELECT year, pub_date FROM articles WHERE article_id=?", (pmcid,)).fetchone()
        listed = (old and old["pub_date"]) or ""
        # First public date: the earlier of the database's date and a full date in the XML. The database
        # writes 1 January, or the first of a month, when it knows only the year or month: then the XML decides.
        filler = (listed[4:] == "-01-01" and x["pub_date"][:4] == listed[:4]) or (listed[8:] == "01" and x["pub_date"][:7] == listed[:7])
        if not listed or (len(x["pub_date"]) == 10 and (x["pub_date"] < listed or filler)):
            row["pub_date"] = x["pub_date"]
        if not old or not old["year"]:
            row["year"] = int(x["pub_date"][:4])
    if x["title"]:
        row["title"] = x["title"]
    if x["journal"]:
        row["journal"] = x["journal"]
    if x["ids"].get("doi"):
        row["doi"] = x["ids"]["doi"].lower()
    db.upsert(con, "articles", row, "article_id")
    ct = (x["case_text"] or x["body"])[:20000]
    for i, p in enumerate(pts or [dict(age=None, sex=context.pronoun_sex(text), quote="")]):
        db.upsert(con, "cases", dict(case_id=f"{pmcid}_m{i}", article_id=pmcid, age=p["age"], sex=p["sex"],
                                     text=ct if i == 0 else p["quote"]), "case_id")
    for f in r["figs"]:
        con.execute("INSERT OR IGNORE INTO figures(figure_id,article_id,path,label,caption,source) VALUES(?,?,?,?,?,'pmc')",
                    (f["figure_id"], pmcid, f["path"], f["label"], f["caption"]))


def fetch(cfg, threads=6, limit=0) -> dict:
    """Download every pending article. Safe to interrupt and rerun."""
    con, log = db.connect(cfg), logger(cfg, "fetch")
    root = Path(cfg["data_dir"]) / "originals"
    ids = [r[0] for r in con.execute("SELECT article_id FROM articles WHERE source='pmc' AND status IN('pending','error') "
                                     "ORDER BY article_id" + (f" LIMIT {int(limit)}" if limit else ""))]
    log.info("fetch: %d articles pending", len(ids))
    st = defaultdict(int)
    ids, bar = iter(ids), tqdm(total=len(ids), desc="fetch", unit="article")
    with ThreadPoolExecutor(threads) as ex:
        # only a short queue is kept: a finished article holds its full text, and there are hundreds of thousands
        fut = {ex.submit(fetch_one, p, root): p for p in itertools.islice(ids, 8 * threads)}
        try:
            while fut:
                f = next(as_completed(fut))
                p = fut.pop(f)
                bar.update(1)
                for nxt in itertools.islice(ids, 1):
                    fut[ex.submit(fetch_one, nxt, root)] = nxt
                try:
                    r = f.result()
                except net.NotFound as e:
                    r = dict(status="not_in_bucket", note=str(e))
                except Exception as e:
                    r = dict(status="error", note=f"{type(e).__name__}: {e}"[:300])
                with con:
                    store(con, p, r)
                st[r["status"]] += 1
        except KeyboardInterrupt:
            for f in fut:
                f.cancel()
            raise
    bar.close()
    log.info("fetch: %s", dict(st))
    return dict(st)
