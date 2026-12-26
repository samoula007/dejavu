"""Pair lists, duplicate clusters, annual denominators, adjudicated estimates and upload bundle."""
from __future__ import annotations
import csv, json, platform, statistics, zipfile
from collections import Counter, defaultdict
from importlib import metadata
from pathlib import Path
from . import context, db, stats
from .config import fingerprint, logger

CAPTION = "AND trim(coalesce(f.caption, '')) != ''"      # an article counts only through figures that can be used
PAIR_SQL = """SELECT m.*, c.exact, c.hamming, c.votes, a.article_id art_a, b.article_id art_b, a.figure_id fig_a, b.figure_id fig_b,
  a.x ax,a.y ay,a.w aw,a.h ah,b.x bx,b.y by_,b.w bw,b.h bh, fa.path path_a, fb.path path_b,
  fa.label label_a, fb.label label_b, fa.caption cap_a, fb.caption cap_b, fa.case_id case_a, fb.case_id case_b
  FROM matches m JOIN candidates c ON c.a=m.a AND c.b=m.b JOIN panels a ON a.panel_id=m.a JOIN panels b ON b.panel_id=m.b
  JOIN figures fa ON fa.figure_id=a.figure_id JOIN figures fb ON fb.figure_id=b.figure_id
  WHERE m.tier!='reject' ORDER BY m.a, m.b"""


def captioned(p: dict, cfg) -> bool:
    return not cfg["study"].get("require_caption") or all((p[k] or "").strip() for k in ("cap_a", "cap_b"))


def pair_scope(p, a, b, cfg, months=None) -> str:
    return scope(a, b, cfg, months) if captioned(p, cfg) else "figure without caption"


def pairs(con) -> list[dict]:
    return [dict(r) for r in con.execute(PAIR_SQL)]


def index_article(a: dict, s: dict) -> bool:
    d = str(a.get("pub_date") or a.get("year") or "")
    m = d[:7] if len(d) >= 7 else d[:4] + "-07"
    return s["index_start"] <= m <= s["index_end"]


def scope(a: dict, b: dict, cfg, months=None) -> str:
    """Where a pair stands in the study design. Only 'primary' pairs can enter the primary outcome.

    Two articles published on one day (or with dates too coarse to order) count like any other pair:
    the image still belongs to two histories. One of them, the higher PMCID, is the counted article."""
    s = cfg["study"]
    if s["exclude_retracted"] and (a.get("is_retracted") or b.get("is_retracted")):
        return "already retracted"
    if context.translation(a, b):       # the same paper in another language is routine, not reuse
        return "translation"
    L = context.links(a, b)
    if L["months_apart"] is None:       # a date is missing altogether
        return "order unknown"
    if not index_article(a if L["later"] == a["article_id"] else b, s):
        return "later article outside index period"
    return "primary" if L["months_apart"] <= (months or s["lookback_months"]) else "outside look-back"


def article(con, aid) -> dict:
    r = con.execute("SELECT * FROM articles WHERE article_id=?", (aid,)).fetchone()
    return dict(r) if r else dict(article_id=aid)


def components(edges):
    par = {}

    def find(x):
        par.setdefault(x, x)
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for a, b in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            par[max(ra, rb)] = min(ra, rb)
    out = defaultdict(list)
    for x in list(par):
        out[find(x)].append(x)
    return sorted((sorted(v) for v in out.values()), key=lambda v: (-len(v), v[0]))


def clusters(prs, hub):
    """Image clusters: panels connected by verified matches, so one image counts once."""
    art = {}
    for p in prs:
        art[p["a"]], art[p["b"]] = p["art_a"], p["art_b"]
    out = []
    for i, c in enumerate(components([(p["a"], p["b"]) for p in prs]), 1):
        A = sorted({art[x] for x in c})
        out.append(dict(cluster=i, panels=len(c), articles=len(A), possible_stock_image=int(len(A) > hub),
                        article_ids=" ".join(A), panel_ids=" ".join(map(str, c))))
    return out


def _w(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


def annual(con):
    fr = dict(con.execute("SELECT year, count(*) FROM frame GROUP BY year").fetchall())
    q = """SELECT a.year, a.arm, count(*) n, sum(a.status='ok') retrieved, sum(a.status='no_images_in_bucket') no_images,
      sum(a.status='no_figures') no_figures, sum(a.status IN('error','pending','not_in_bucket')) not_retrieved,
      sum(a.is_retracted) retracted,
      sum(EXISTS(SELECT 1 FROM panels p JOIN figures f USING(figure_id) WHERE p.article_id=a.article_id AND p.kind='photo' """ + CAPTION + """)) with_eligible_panel,
      sum(EXISTS(SELECT 1 FROM panels p JOIN figures f USING(figure_id) WHERE p.article_id=a.article_id AND p.kind='photo' """ + CAPTION + """)
          AND EXISTS(SELECT 1 FROM cases c WHERE c.article_id=a.article_id AND (c.age IS NOT NULL OR c.sex IS NOT NULL))) with_patient_facts
      FROM articles a GROUP BY a.year, a.arm ORDER BY a.year, a.arm"""
    return [dict(frame=fr.get(r["year"], ""), **dict(r)) for r in con.execute(q)]


def run(cfg) -> dict:
    con, log = db.connect(cfg), logger(cfg, "report")
    out = Path(cfg["data_dir"]) / "results"
    out.mkdir(exist_ok=True)
    prs, rows, cache = pairs(con), [], {}
    A = lambda i: cache.setdefault(i, article(con, i))
    for p in prs:
        L = context.links(A(p["art_a"]), A(p["art_b"]))
        rows.append(dict(pair=f"{p['a']}-{p['b']}", scope=pair_scope(p, A(p["art_a"]), A(p["art_b"]), cfg), tier=p["tier"], article_a=p["art_a"], article_b=p["art_b"], figure_a=p["fig_a"], figure_b=p["fig_b"],
                         agreement=p["ncc"], blocks_agreeing=p["frac"], blocks=p["blocks"], inliers=p["inliers"], overlap_a=p["overlap_a"],
                         overlap_b=p["overlap_b"], transform=p["transform"], rotation=p["rotation"], mirrored=p["mirrored"], inverted=p["inverted"],
                         scale=p["scale"], local_difference=p["local_diff"], conflict=p["conflict"], exact=p["exact"], hamming=p["hamming"], votes=p["votes"],
                         earlier=L["earlier"], later=L["later"], months_apart=L["months_apart"], n_shared_authors=len(L["shared_authors"]),
                         later_cites_earlier=L["later_cites_earlier"], same_country=L["same_country"],
                         doi_a=A(p["art_a"]).get("doi"), doi_b=A(p["art_b"]).get("doi"),
                         retracted_a=A(p["art_a"]).get("is_retracted"), retracted_b=A(p["art_b"]).get("is_retracted")))
    _w(out / "candidate_pairs.csv", rows)
    cl = clusters([p for p in prs if p["tier"] == "strong"], cfg["hub_articles"])
    _w(out / "clusters.csv", cl)
    an = annual(con)
    _w(out / "annual_denominators.csv", an)
    kinds = dict(con.execute("SELECT kind, count(*) FROM panels GROUP BY kind").fetchall())
    disk = {}
    for k in ("originals", "features", "retrieval"):
        d = Path(cfg["data_dir"]) / k
        disk[k + "_gb"] = round(sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / 1e9, 2) if d.exists() else 0
    s = dict(config=fingerprint(cfg), disk=disk, frame=con.execute("SELECT count(*) FROM frame").fetchone()[0], articles=con.execute("SELECT count(*) FROM articles").fetchone()[0],
             figures=dict(con.execute("SELECT status, count(*) FROM figures GROUP BY status").fetchall()), panels=kinds,
             tiers=dict(con.execute("SELECT tier, count(*) FROM matches GROUP BY tier").fetchall()),
             pairs_by_scope=dict(Counter(r["scope"] for r in rows)), study=cfg["study"], retractions=db.get_meta(con, "retractions"),
             strong_clusters=len(cl), articles_in_strong_clusters=len({a for c in cl for a in c["article_ids"].split()}),
             process=db.get_meta(con, "process_stats"), retrieve=db.get_meta(con, "retrieve_stats"), verify=db.get_meta(con, "verify_stats"),
             note="Algorithmic candidates only. No pair is a finding until two reviewers have confirmed it.")
    (out / "summary.json").write_text(json.dumps(s, indent=1))
    log.info("report: %s", {k: s[k] for k in ("articles", "panels", "tiers", "strong_clusters")})
    return s


def category(d: dict) -> str:
    """Protocol categories A-G derived from the three separate judgements."""
    if d.get("image") == "different":
        return "F"
    if d.get("image") == "related":   # another exposure or slice of the same patient, not the same picture
        return "G"
    if d.get("image") != "same":
        return "unresolved image"
    if d.get("disclosure") == "attributed":
        return "A"
    if d.get("patient") == "incompatible":
        return "E1" if len(d.get("discordant") or []) >= 2 else "E2"
    if d.get("patient") == "same":
        return "B" if d.get("disclosure") == "cited" else "C" if d.get("disclosure") == "none" else "D"
    return "D"


def gaps(rows) -> dict:
    """Time between the two publications, one value per article pair."""
    out = {}
    for name, keep in (("incompatible (E1)", ("E1",)), ("incompatible (E1 or E2)", ("E1", "E2")), ("any reuse", tuple("ABCD") + ("E1", "E2"))):
        g = {(r["earlier"], r["later"]): r["months_apart"] for r in rows if r["category"] in keep and r["months_apart"] is not None}
        v = sorted(g.values())
        if v:
            out[name] = dict(article_pairs=len(v), mean=round(statistics.mean(v), 1), sd=round(statistics.stdev(v), 1) if len(v) > 1 else None,
                             median=round(statistics.median(v), 1), range=[v[0], v[-1]], same_day=sum(x == 0 for x in v))
    return out


def analyse(cfg, files: list[str]) -> dict:
    """Agreement between two reviewers, and prevalence from the consensus decisions."""
    con, log = db.connect(cfg), logger(cfg, "analyse")
    revs = {}
    for f in files:
        j = json.loads(Path(f).read_text())
        revs.setdefault(j["reviewer"], {}).update({k: v for k, v in j["decisions"].items() if v.get("complete") or v.get("image") == "different"})
    out = Path(cfg["data_dir"]) / "results"
    out.mkdir(exist_ok=True)
    prs = {f"{p['a']}-{p['b']}": p for p in pairs(con)}
    comp = {x: i for i, c in enumerate(components([(p["a"], p["b"]) for p in prs.values()])) for x in c}
    ind = [r for r in revs if r != "consensus"]
    res = dict(reviewers={r: len(v) for r, v in revs.items()})
    if len(ind) == 2:
        a, b = (revs[r] for r in ind)
        k = [x for x in a if x in b and x in prs]
        if k:
            for name, fn in (("image", lambda d: d["image"]), ("patient", lambda d: d.get("patient") or "not assessed"),
                             ("category", lambda d: category(d)[0])):
                u, v = [fn(a[x]) for x in k], [fn(b[x]) for x in k]
                res[f"kappa_{name}"] = dict(n=len(k), kappa=round(stats.kappa(u, v), 3), agreement=round(sum(x == y for x, y in zip(u, v)) / len(k), 3),
                                            ci=[round(z, 3) for z in stats.kappa_ci(u, v, [comp[prs[x]["a"]] for x in k])])
            res["disagreements"] = [x for x in k if category(a[x]) != category(b[x])]
    final = dict(revs.get("consensus", {}))
    if len(ind) == 2:
        for x in set(revs[ind[0]]) & set(revs[ind[1]]):
            if x not in final and category(revs[ind[0]][x]) == category(revs[ind[1]][x]):
                final[x] = revs[ind[0]][x]
    elif len(ind) == 1 and not final:
        final = revs[ind[0]]
        res["warning"] = "single reviewer: exploratory only"
    final = {k: v for k, v in final.items() if k in prs}
    want = {k for k, p in prs.items() if p["tier"] in ("strong", "review") and pair_scope(p, article(con, p["art_a"]), article(con, p["art_b"]), cfg) in ("primary", "order unknown")}
    res["adjudicated_pairs"], res["pending_pairs"] = len(final), len(want - set(final))
    res["categories_by_pair"] = dict(Counter(category(d) for d in final.values()))
    for t in ("strong", "review", "layout"):
        x = [d for k, d in final.items() if prs[k]["tier"] == t and d["image"] in ("same", "related", "different")]
        res[f"ppv_{t}"] = stats.fmt(sum(d["image"] == "same" for d in x), len(x))
    look = [cfg["study"]["lookback_months"], *cfg["study"].get("lookback_sensitivity", [])]
    rows, hits, cl = [], defaultdict(set), set()
    for k, d in final.items():
        p, c = prs[k], category(d)
        a_, b_ = article(con, p["art_a"]), article(con, p["art_b"])
        L, sc = context.links(a_, b_), pair_scope(p, a_, b_, cfg)
        rows.append(dict(pair=k, category=c, scope=sc, months_apart=L["months_apart"], tier=p["tier"], earlier=L["earlier"], later=L["later"], image=d["image"], patient=d.get("patient"),
                         disclosure=d.get("disclosure"), discordant=" ".join(d.get("discordant") or []), modifications=" ".join(d.get("modifications") or []),
                         confidence=d.get("confidence"), notes=d.get("notes")))
        if c in ("E1", "E2"):
            for m in look:
                if pair_scope(p, a_, b_, cfg, m) == "primary":
                    hits[(c, m)].add(L["later"])
            if c == "E1" and sc == "primary":
                cl.add(comp[p["a"]])
    _w(out / "adjudicated_pairs.csv", rows)
    elig = Counter()
    for r in con.execute("""SELECT a.article_id, a.arm, a.pub_date, a.year, a.is_retracted FROM articles a WHERE EXISTS(SELECT 1 FROM panels p JOIN figures f USING(figure_id)
          WHERE p.article_id=a.article_id AND p.kind='photo' """ + CAPTION + """)"""):
        if index_article(dict(r), cfg["study"]) and not (cfg["study"]["exclude_retracted"] and r["is_retracted"]):
            elig[r["arm"]] += 1
    arm = {r[0]: r[1] for r in con.execute("SELECT article_id, arm FROM articles")}
    res["clusters_with_incompatible_histories"] = len(cl)
    res["months_between_publications"] = gaps(rows)
    F = lambda s, a, n: stats.fmt(sum(arm.get(x) == a for x in s), n)
    res["index_articles_by_arm"] = {a: dict(
        primary=f"E1, {look[0]}-month look-back: " + F(hits[("E1", look[0])], a, n),
        **{f"sensitivity_{m}_months": F(hits[("E1", m)], a, n) for m in look[1:]},
        sensitivity_E1_or_E2=F(hits[("E1", look[0])] | hits[("E2", look[0])], a, n)) for a, n in elig.items()}
    res["interpretation"] = ("Detected within the searched pilot corpus. Pilot proportions are not prevalence estimates: the chance that both "
                             "copies of a reused image were sampled is roughly the square of the sampling fraction.")
    (out / "adjudication_summary.json").write_text(json.dumps(res, indent=1))
    log.info("analyse: %s", json.dumps(res, indent=1))
    return res


def bundle(cfg) -> Path:
    """Everything needed for remote analysis. No images and no article text are included."""
    d = Path(cfg["data_dir"])
    dest = d / "upload_bundle.zip"
    env = dict(python=platform.python_version(), system=platform.platform(), machine=platform.machine(), workers=cfg["workers"], config=cfg,
               packages={p: metadata.version(p) for p in ("numpy", "opencv-python-headless", "faiss-cpu", "pandas", "pyarrow") if _has(p)})
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("environment.json", json.dumps(env, indent=1))
        for pat in ("results/*.csv", "results/*.json", "validation/*", "controls/*.csv", "logs/*.log", "decisions/*.json"):
            for f in sorted(d.glob(pat)):
                z.write(f, f.relative_to(d))
    return dest


def _has(p):
    try:
        return bool(metadata.version(p))
    except metadata.PackageNotFoundError:
        return False
