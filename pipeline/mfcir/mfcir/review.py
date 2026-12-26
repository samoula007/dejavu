"""Export candidate pairs to a standalone, offline HTML review tool."""
from __future__ import annotations
import base64, json, random
from pathlib import Path
import cv2
import numpy as np
from . import context, db, features, imgio, report, verify
from .config import fingerprint, logger

SIDE = 720


def _uri(img, q=82):
    ok, b = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
    return "data:image/jpeg;base64," + base64.b64encode(b).decode()


def landmarks(A, B, M, mirrored, inverted, n=40):
    """Matched keypoints that agree with the final registration, spread over the image."""
    (ga, ka, da), (gb, kb, d2) = A, B
    if len(ka) < 2 or len(kb) < 2:
        return []
    nm = {(0, 0): "orig", (1, 0): "mirror", (0, 1): "invert", (1, 1): "mirror_invert"}[(int(bool(mirrored)), int(bool(inverted)))]
    bi, ai = verify.ratio_match(features.variant(d2, nm), da, 0.85)
    if not len(bi):
        return []
    p = np.column_stack([kb[bi, :2], np.ones(len(bi))]) @ M.T
    ok = np.linalg.norm(p[:, :2] - ka[ai, :2], axis=1) < 5
    pa, pb = ka[ai[ok], :2] / [ga.shape[1], ga.shape[0]], kb[bi[ok], :2] / [gb.shape[1], gb.shape[0]]
    if not len(pa):
        return []
    keep, seen = [], set()
    for i, (x, y) in enumerate(pa):
        c = (int(x * 7), int(y * 7))
        if c not in seen:
            seen.add(c)
            keep.append(i)
    return [[round(float(v), 4) for v in (*pa[i], *pb[i])] for i in keep[:n]]


def _article(con, aid, cap, label, case_id):
    a = report.article(con, aid)
    J = lambda k: json.loads(a[k]) if a.get(k) and str(a[k])[:1] == "[" else []
    cs = [dict(r) for r in con.execute("SELECT * FROM cases WHERE article_id=? ORDER BY case_id", (aid,))]
    own = [c for c in cs if c["case_id"] == case_id] or cs
    return dict(id=aid, title=a.get("title") or "", journal=a.get("journal") or "", date=str(a.get("pub_date") or a.get("year") or ""),
                doi=a.get("doi") or "", pmid=a.get("pmid") or "", pmcid=aid if str(aid).startswith("PMC") else "", authors=J("authors")[:30],
                countries=J("countries"), affiliations=J("affiliations")[:8], retracted=bool(a.get("is_retracted")), license=a.get("license") or "",
                abstract=(a.get("abstract") or "")[:4000], label=label or "", caption=cap or "", linked_case=bool(case_id and own and own[0]["case_id"] == case_id),
                patients=[dict(age=c["age"], sex=c["sex"]) for c in own[:8]], case_text="\n\n".join((c["text"] or "")[:9000] for c in own[:2]),
                laterality=context.laterality(cap or ""), attribution=context.attribution(cap or ""))


def planned(cfg, prs, layouts, scope_of, art, sample, n_layout):
    """Review plan of the full study (registered): every strong match; weaker matches between articles that share an
    author or already have a strong match; random samples of the other weaker matches and of the shared layouts."""
    ok = [p for p in prs if scope_of(p) in ("primary", "order unknown")]
    strong = [p for p in ok if p["tier"] == "strong"]
    linked = {(p["art_a"], p["art_b"]) for p in strong}
    near, rest = [], []
    for p in ok:
        if p["tier"] == "review":
            same = (p["art_a"], p["art_b"]) in linked or context.links(art(p["art_a"]), art(p["art_b"]))["shared_authors"]
            (near if same else rest).append(p)
    lay = [p for p in layouts if scope_of(p) in ("primary", "order unknown")]
    rng = random.Random(cfg["seed"] + 2)
    strata = dict(strong=(strong, len(strong)), weaker_related=(near, len(near)), weaker_sample=(rng.sample(rest, min(sample, len(rest))), len(rest)),
                  layout_sample=(rng.sample(lay, min(n_layout, len(lay))), len(lay)))
    with open(Path(cfg["data_dir"]) / "results" / "review_selection.csv", "w", encoding="utf-8") as f:
        f.write("pair,stratum,selected,stratum_size\n")
        for k, (sel, n) in strata.items():
            f.writelines(f"{p['a']}-{p['b']},{k},{len(sel)},{n}\n" for p in sel)
    return [p for sel, _ in strata.values() for p in sel], {k: f"{len(s)} of {n}" for k, (s, n) in strata.items()}


def export(cfg, per_file=100, tiers=("strong", "review"), limit=0, everything=False, audit=0, plan=False, sample=500, layouts=300) -> list[Path]:
    con, log = db.connect(cfg), logger(cfg, "review")
    allp = report.pairs(con)
    prs = [p for p in allp if p["tier"] in tiers]
    art, n0 = {}, len(prs)
    A_ = lambda i: art.setdefault(i, report.article(con, i))
    usable = lambda p: report.pair_scope(p, A_(p["art_a"]), A_(p["art_b"]), cfg) in ("primary", "order unknown")
    if plan:
        (Path(cfg["data_dir"]) / "results").mkdir(exist_ok=True)
        prs, info = planned(cfg, prs, [p for p in allp if p["tier"] == "layout"],
                            lambda p: report.pair_scope(p, A_(p["art_a"]), A_(p["art_b"]), cfg), A_, sample, layouts)
        log.info("review plan: %s", info)
    elif not everything:   # reviewers see only pairs that the design can use
        prs = [p for p in prs if usable(p)]
        log.info("review: %d of %d pairs are out of scope (retracted, or outside the index period or look-back)", n0 - len(prs), n0)
    if audit:            # a random sample of the pairs set aside as shared layouts, mixed in unmarked
        lay = [p for p in allp if p["tier"] == "layout" and usable(p)]
        prs += random.Random(cfg["seed"] + 1).sample(lay, min(audit, len(lay)))
        log.info("review: %d of %d shared-layout pairs added as an audit sample", min(audit, len(lay)), len(lay))
    hub = {}
    for c in report.clusters([p for p in prs if p["tier"] == "strong"], cfg["hub_articles"]):
        for x in c["panel_ids"].split():
            hub[int(x)] = c
    # random order, so that reviewers cannot guess the score; pairs from the same two articles stay together
    rng, rank = random.Random(cfg["seed"]), {}
    rng.shuffle(prs)
    for p in prs:
        rank.setdefault((p["art_a"], p["art_b"]), len(rank))
    prs.sort(key=lambda p: rank[(p["art_a"], p["art_b"])])
    prs = prs[:limit] if limit else prs
    out = Path(cfg["data_dir"]) / "review"
    out.mkdir(exist_ok=True)
    for f in out.glob("review_*.html"):
        f.unlink()
    tpl, files = (Path(__file__).parent / "data/review.html").read_text(encoding="utf-8"), []
    for s in range(0, len(prs), per_file):
        items = []
        for p in prs[s:s + per_file]:
            ia = imgio.crop(imgio.read(p["path_a"]), (p["ax"], p["ay"], p["aw"], p["ah"]))
            ib = imgio.crop(imgio.read(p["path_b"]), (p["bx"], p["by_"], p["bw"], p["bh"]))
            wa, _ = imgio.fit(ia, cfg["work_side"], 300)      # same size as in verification
            wb, _ = imgio.fit(ib, cfg["work_side"], 300)
            M = np.array(json.loads(p["matrix"]))
            f = min(1.0, SIDE / max(wa.shape[:2]))
            size = (round(wa.shape[1] * f), round(wa.shape[0] * f))
            col = lambda im: im if im.ndim == 3 else cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
            al = cv2.warpAffine(col(wb), (np.diag([f, f, 1.0]) @ M)[:2], size, flags=cv2.INTER_AREA, borderValue=(128, 128, 128))
            lm = landmarks(verify.prepare(imgio.gray(ia), cfg), verify.prepare(imgio.gray(ib), cfg), M, p["mirrored"], p["inverted"])
            A, B = report.article(con, p["art_a"]), report.article(con, p["art_b"])
            c = hub.get(p["a"])
            items.append(dict(
                id=f"{p['a']}-{p['b']}", a=_uri(imgio.fit(ia, SIDE)[0]), b=_uri(imgio.fit(ib, SIDE)[0]), a2=_uri(cv2.resize(col(wa), size, interpolation=cv2.INTER_AREA)),
                b2=_uri(al), points=lm, cluster=None if not c else dict(id=c["cluster"], articles=c["articles"], stock=bool(c["possible_stock_image"])),
                metrics=dict(tier=p["tier"], agreement=p["ncc"], blocks_agreeing=p["frac"], blocks=p["blocks"], keypoints=p["inliers"],
                             overlap_a=p["overlap_a"], overlap_b=p["overlap_b"], transform=p["transform"], rotation=p["rotation"], scale=p["scale"],
                             ssim=p["ssim"], local_difference=p["local_diff"], inverted=bool(p["inverted"])),
                A=_article(con, p["art_a"], p["cap_a"], p["label_a"], p["case_a"]), B=_article(con, p["art_b"], p["cap_b"], p["label_b"], p["case_b"]),
                links=context.links(A, B)))
        n = s // per_file + 1
        doc = dict(file=f"review_{n:03d}", config=fingerprint(cfg), items=items)
        js = json.dumps(doc, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        path = out / f"review_{n:03d}.html"
        path.write_text(tpl.replace("/*DATA*/null", js), encoding="utf-8")
        files.append(path)
    log.info("review: %d pairs in %d file(s) under %s", len(prs), len(files), out)
    return files
