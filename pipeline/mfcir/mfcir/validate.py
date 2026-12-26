"""Blinded sensitivity/specificity assessment on the images already processed.

Source images are assigned to development or held-out sets by ARTICLE, so no source image,
and no other image from the same article, appears in both.
"""
from __future__ import annotations
import csv, hashlib, json, multiprocessing as mp, time
from pathlib import Path
import cv2
import faiss
import numpy as np
from tqdm import tqdm
from . import db, hashing, imgio, stats, synth, verify
from .config import fingerprint, logger
from .process import index_features
from .retrieve import LocalIndex, load_shards, top_per_query


def partition(article_id: str, seed: int) -> str:
    return "dev" if int(hashlib.sha256(f"{seed}:{article_id}".encode()).hexdigest(), 16) % 10 < 3 else "test"


def _load(p):
    return imgio.gray(imgio.crop(imgio.read(p[0]), p[1]))


def _build(job):
    """Make one altered image and its retrieval signature."""
    fam, src, others, seed, cfg = job
    cv2.setNumThreads(1)
    g = synth.make(fam, _load(src), seed, [_load(o) for o in others])
    return g, hashing.codes(g), index_features(g, cfg)


def _score(job):
    ga, pb, hint, ham = job
    return verify.compare(verify.prepare(ga, verify._CFG), verify._load(*pb), verify._CFG, hint, ham)


def _score_files(job):
    pa, pb = job
    return verify.compare(verify._load(*pa), verify._load(*pb), verify._CFG, None, None)


def shared_cells(cfg, rows):
    """The coarse cells of the finished search, so that the test uses the very index that the search used."""
    f = sorted((Path(cfg["data_dir"]) / "retrieval").glob("*/cells.npy"), key=lambda p: p.stat().st_mtime)
    if not f:
        return None
    cent = np.load(f[-1])
    q = faiss.IndexFlatL2(128) if len(cent) < 8192 else faiss.IndexHNSWFlat(128, 32)
    if len(cent) >= 8192:
        q.hnsw.efConstruction, q.hnsw.efSearch = 80, 64
    q.add(cent)
    return q


def run(cfg: dict, split: str = "test", per_family: int = 50, negatives: int = 1000) -> dict:
    con, log, t0 = db.connect(cfg), logger(cfg, "validate"), time.time()
    rng = np.random.default_rng(cfg["seed"] + (split == "test"))
    rows = [dict(r) for r in con.execute(
        "SELECT p.panel_id, p.article_id, substr(p.codes,1,16) codes, p.x,p.y,p.w,p.h, p.n_kp, f.path, coalesce(f.image_type,'') t "
        "FROM panels p JOIN figures f USING(figure_id) WHERE p.kind='photo' AND trim(coalesce(f.caption,''))!='' ORDER BY p.figure_id, p.idx")]
    if len(rows) < 50:
        raise SystemExit("Validation needs at least 50 eligible panels.")
    loc = lambda r: (r["path"], (r["x"], r["y"], r["w"], r["h"]))
    pool_rows = [r for r in rows if partition(r["article_id"], cfg["seed"]) == split]
    first = {}
    for r in (pool_rows[i] for i in rng.permutation(len(pool_rows))):
        first.setdefault(r["article_id"], r)       # one source image per article
    src = list(first.values())
    fams = list(synth.FAMILIES)
    r_ = cfg["retrieval"]
    # panels already known to duplicate a source are not counted as false positives
    known = {}
    for a, b in con.execute("SELECT a,b FROM matches WHERE tier IN('strong','review')"):
        known.setdefault(a, set()).add(b)
        known.setdefault(b, set()).add(a)
    log.info("validate[%s]: %d source articles, %d families x %d, gallery %d panels", split, len(src), len(fams), per_family, len(rows))

    ids = np.array([r["panel_id"] for r in rows])
    pos = {int(p): i for i, p in enumerate(ids)}
    codes = np.stack([np.frombuffer(r["codes"], np.uint8) for r in rows])
    bi = faiss.IndexBinaryFlat(128)
    bi.add(np.ascontiguousarray(codes))
    jobs, meta = [], []
    for f in fams:
        for i in rng.choice(len(src), per_family, replace=per_family > len(src)):
            s = src[int(i)]
            oth = [loc(src[int(j)]) for j in rng.choice(len(src), 3)] if "montage" in f else []
            jobs.append((f, loc(s), oth, int(rng.integers(1 << 31)), cfg))
            meta.append((f, s))
    ctx = mp.get_context("spawn")
    with ctx.Pool(cfg["workers"], verify._init, (cfg,)) as pool:
        made = list(tqdm(pool.imap(_build, jobs, chunksize=8), total=len(jobs), desc="alter", unit="img"))
        qrow = np.repeat(np.arange(len(made)), [len(m[2][0]) for m in made])
        D, A, L = (np.concatenate([m[2][k] for m in made]) for k in range(3))
        q_, t_, v_, w_ = [], [], [], []
        quant = shared_cells(cfg, rows)
        for sh in tqdm(load_shards(con, cfg), desc="search", unit="shard"):
            owner = np.repeat(np.array([pos.get(p, -1) for p in sh["pid"].tolist()], np.int64), sh["n"])
            ix = LocalIndex(sh["desc"], sh["ang"], sh["lsz"], owner, cfg, quant)
            for s in range(0, len(D), 100_000):
                z = ix.query(D[s:s + 100_000], A[s:s + 100_000], L[s:s + 100_000], qrow[s:s + 100_000],
                             lambda q, t: t < 0, r_["variants"], r_)
                for acc, x in zip((q_, t_, v_, w_), z):
                    acc.append(x)
        q, t, v, w = top_per_query(*(np.concatenate(x) for x in (q_, t_, v_, w_)), r_["top_n"] + 1)
        hits = {}
        for a, b, c, d in zip(q.tolist(), t.tolist(), v.tolist(), w.tolist()):
            hits.setdefault(a, {})[b] = (c, r_["variants"][d])
        recs, sj, fj, fm = [], [], [], []
        for i, ((f, s), m) in enumerate(zip(meta, made)):
            Dh, Ih = bi.search(np.ascontiguousarray(m[1]), min(32, len(rows)))
            ham = {}
            for d, j in zip(Dh.ravel().tolist(), Ih.ravel().tolist()):
                if d <= r_["hash_radius"]:
                    ham[j] = min(d, ham.get(j, 999))
            ham = dict(sorted(ham.items(), key=lambda z: z[1])[: r_["hash_top_n"] + 1])
            si, h = pos[s["panel_id"]], hits.get(i, {})
            recs.append(dict(split=split, family=f, source=s["panel_id"], article=s["article_id"], type=s["t"],
                             keypoints=s["n_kp"], local=int(si in h), votes=h.get(si, (0, ""))[0], hash=int(si in ham),
                             hamming=ham.get(si, "")))
            sj.append((m[0], loc(s), h[si][1] if si in h else None, ham.get(si)))
            ok = {si} | {pos[x] for x in known.get(s["panel_id"], ()) if x in pos}
            others = [j for j in sorted(h, key=lambda j: -h[j][0]) if j not in ok and rows[j]["article_id"] != s["article_id"]]
            if "montage" not in f:            # a montage truly contains other source images
                for j in others[:2]:
                    fj.append((m[0], loc(rows[j]), h[j][1], ham.get(j)))
                    fm.append((i, rows[j]["panel_id"]))
        res = list(tqdm(pool.imap(_score, sj, chunksize=8), total=len(sj), desc="score positives", unit="pair"))
        fres = list(tqdm(pool.imap(_score, fj, chunksize=8), total=len(fj), desc="score lookalikes", unit="pair"))
        by_t = {}
        for r in pool_rows:
            by_t.setdefault(r["t"], []).append(r)
        neg = []
        for kind, n in (("random pair", negatives // 3), ("same image type", negatives // 3), ("same article, other image", negatives // 3)):
            by_a = {}
            for r in pool_rows:
                by_a.setdefault(r["article_id"], []).append(r)
            multi = [x for x in by_a.values() if len(x) > 1]
            types = [x for x in by_t.values() if len(x) > 1]
            seen = set()
            for _ in range(n * 6):
                if len(seen) >= n:
                    break
                if kind == "random pair":
                    a, b = (pool_rows[int(i)] for i in rng.choice(len(pool_rows), 2, replace=False))
                else:
                    G = multi if kind.startswith("same article") else types
                    if not G:
                        break
                    g = G[int(rng.choice(len(G), p=np.array([len(x) for x in G]) / sum(len(x) for x in G)))]
                    a, b = (g[int(i)] for i in rng.choice(len(g), 2, replace=False))
                key = (min(a["panel_id"], b["panel_id"]), max(a["panel_id"], b["panel_id"]))
                if key in seen or (kind != "same article, other image" and a["article_id"] == b["article_id"]) \
                        or key[1] in known.get(key[0], ()):
                    continue
                seen.add(key)
                neg.append((kind, key, loc(a), loc(b)))
        nres = list(tqdm(pool.imap(_score_files, [(a, b) for _, _, a, b in neg], chunksize=8), total=len(neg),
                         desc="score negatives", unit="pair"))

    out = Path(cfg["data_dir"]) / "validation"
    out.mkdir(exist_ok=True)
    for r, s in zip(recs, res):
        got = r["local"] or r["hash"]
        r.update(retrieved=int(bool(got)), tier=s["tier"], ncc=s["ncc"], inliers=s["inliers"], blocks=s["blocks"], conflict=s.get("conflict"),
                 transform_found=s.get("transform", ""), end_to_end=int(bool(got) and s["tier"] == "strong"),
                 end_to_end_any=int(bool(got) and s["tier"] in ("strong", "review")))
    _csv(out / f"positives_{split}.csv", recs)
    negr = [dict(split=split, kind=k, a=key[0], b=key[1], tier=s["tier"], ncc=s["ncc"], inliers=s["inliers"], blocks=s["blocks"])
            for (k, key, _, _), s in zip(neg, nres)]
    negr += [dict(split=split, kind="retrieved lookalike", a=recs[i]["source"], b=p, tier=s["tier"], ncc=s["ncc"],
                  inliers=s["inliers"], blocks=s["blocks"]) for (i, p), s in zip(fm, fres)]
    _csv(out / f"negatives_{split}.csv", negr)

    summ = dict(split=split, config=fingerprint(cfg), source_articles=len(src), gallery=len(rows), families={}, negatives={})
    for f in fams + ["ALL"]:
        x = [r for r in recs if f in ("ALL", r["family"])]
        summ["families"][f] = dict(n=len(x), local=sum(r["local"] for r in x), hash=sum(r["hash"] for r in x),
                                   retrieved=sum(r["retrieved"] for r in x), strong=sum(r["end_to_end"] for r in x),
                                   strong_or_review=sum(r["end_to_end_any"] for r in x))
    for k in dict.fromkeys(r["kind"] for r in negr):
        x = [r for r in negr if r["kind"] == k]
        summ["negatives"][k] = dict(n=len(x), strong=sum(r["tier"] == "strong" for r in x),
                                    review=sum(r["tier"] == "review" for r in x),
                                    max_ncc=max(r["ncc"] for r in x if r["blocks"] >= cfg["verify"]["review_blocks"]) if any(
                                        r["blocks"] >= cfg["verify"]["review_blocks"] for r in x) else None)
    summ["seconds"] = round(time.time() - t0, 1)
    (out / f"summary_{split}.json").write_text(json.dumps(summ, indent=1))
    (out / f"summary_{split}.md").write_text(table(summ))
    log.info("validate[%s] finished in %.0f s; see %s", split, summ["seconds"], out)
    return summ


def _csv(p, rows):
    with open(p, "w", newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


def table(s: dict) -> str:
    L = [f"# Validation, {s['split']} split", "",
         f"Source articles {s['source_articles']}, gallery {s['gallery']} panels, config `{s['config']}`.", "",
         "| Alteration | n | Retrieved: hash | Retrieved: local | Retrieved: any | Detected (strong tier), 95% CI | Strong or review |",
         "|---|---|---|---|---|---|---|"]
    for f, x in s["families"].items():
        L.append(f"| {f} | {x['n']} | {x['hash']} | {x['local']} | {x['retrieved']} | {stats.fmt(x['strong'], x['n'])} | {x['strong_or_review']} |")
    L += ["", "| Negative pairs | n | Called strong | Called review | Highest agreement (blocks >= 8) |", "|---|---|---|---|---|"]
    for k, x in s["negatives"].items():
        L.append(f"| {k} | {x['n']} | {stats.fmt(x['strong'], x['n'])} | {x['review']} | {x['max_ncc']} |")
    L += ["", "Every negative pair called strong or review must be looked at: it can be an undiscovered true duplicate. "
              "\"Same article, other image\" pairs may legitimately share content and are descriptive only."]
    return "\n".join(L) + "\n"
