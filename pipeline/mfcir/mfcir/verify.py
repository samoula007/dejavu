"""Stage 3: geometric verification and registered pixel agreement.

Matching keypoints alone cannot separate one image from two lookalikes or from two images
that share annotations. A pair is therefore registered, and fine texture (band-pass filtered)
is compared block by block. Two radiographs of different patients align anatomically but do
not share fine texture; two copies of one image do.
"""
from __future__ import annotations
import json, math, multiprocessing as mp, time
from functools import lru_cache
import cv2
import numpy as np
from tqdm import tqdm
from . import db, features, hashing, imgio
from .config import fingerprint, logger


def _flip_matrix(w):
    return np.array([[-1, 0, w - 1], [0, 1, 0], [0, 0, 1]], float)


def match(ka, da, kb, db_, wb, name, v):
    """Similarity/affine model mapping B to A under one variant, or None."""
    if len(da) < 4 or len(db_) < 4:
        return None
    bi, ai = ratio_match(features.variant(db_, name), da, v["ratio"])
    if len(bi) < max(4, v["min_inliers"] * 0.6):
        return None
    pb, pa = kb[bi, :2].astype(np.float64), ka[ai, :2].astype(np.float64)
    if "mirror" in name:
        pb = np.column_stack([wb - 1 - pb[:, 0], pb[:, 1]])
    cv2.setRNGSeed(7)
    M, inl = cv2.estimateAffinePartial2D(pb, pa, method=cv2.RANSAC, ransacReprojThreshold=v["ransac_px"],
                                         maxIters=4000, confidence=0.999)
    if M is None:
        return None
    n = _distinct(pa, pb, inl)
    A, inla = cv2.estimateAffine2D(pb, pa, method=cv2.RANSAC, ransacReprojThreshold=v["ransac_px"],
                                   maxIters=4000, confidence=0.999)
    if A is not None:
        sv = np.linalg.svd(A[:, :2], compute_uv=False)
        na = _distinct(pa, pb, inla)
        # accept unequal x/y scaling only when it clearly explains more and stays plausible
        if na >= 1.15 * n and na >= n + 5 and sv[1] > 0 and sv[0] / sv[1] < 1.6 and np.linalg.det(A[:, :2]) > 0:
            M, inl, n = A, inla, na
    s = math.sqrt(abs(np.linalg.det(M[:, :2])))
    if not 0.08 < s < 12:
        return None
    ok = inl.ravel().astype(bool)
    F = _flip_matrix(wb) if "mirror" in name else np.eye(3)
    return dict(n=n, M=np.vstack([M, [0, 0, 1]]) @ F, pa=pa[ok], pb=pb[ok], variant=name)


def ratio_match(q, t, ratio):
    """Lowe ratio test on unit-norm RootSIFT by matrix product. Returns (query index, target index)."""
    q = q.astype(np.float32)
    t = t.astype(np.float32)
    q /= np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-6)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-6)
    S = q @ t.T
    r = np.arange(len(q))
    i1 = S.argmax(1)
    s1 = S[r, i1].copy()
    S[r, i1] = -1
    s2 = S.max(1)
    ok = (2 - 2 * s1) < ratio ** 2 * (2 - 2 * s2)   # squared distances of unit vectors
    return r[ok], i1[ok]


def _distinct(pa, pb, inl):
    ok = inl.ravel().astype(bool)
    a = len({(int(x // 3), int(y // 3)) for x, y in pa[ok]})
    b = len({(int(x // 3), int(y // 3)) for x, y in pb[ok]})
    return min(a, b)


def _band(g, lo=1.0, hi=4.0):
    f = g.astype(np.float32)
    return cv2.GaussianBlur(f, (0, 0), lo) - cv2.GaussianBlur(f, (0, 0), hi)


def _blocks(x, b):
    h, w = x.shape[0] // b * b, x.shape[1] // b * b
    return x[:h, :w].reshape(h // b, b, w // b, b).swapaxes(1, 2).reshape(h // b, w // b, -1)


def agree(ga, gb, M, inverted, v, hull=None, colour=None):
    """Agreement after sub-pixel refinement, or without it where refinement made things worse."""
    a = _agree(ga, gb, M, inverted, v, hull, True, colour)
    if a["ncc"] < 0.9:
        b = _agree(ga, gb, M, inverted, v, hull, False, colour)
        if b["ncc"] > a["ncc"]:
            return b
    return a


def _agree(ga, gb, M, inverted, v, hull, refine, colour=None):
    """Registered agreement of B (warped by M) with A, on the grid of the coarser image."""
    s = math.sqrt(abs(np.linalg.det(M[:2, :2])))
    swap = s > 1.05                      # B is the coarser image: compare on B's grid
    ref, mov, T = (gb, ga, np.linalg.inv(M)) if swap else (ga, gb, M)
    h, w = ref.shape
    if inverted:
        mov = 255 - mov
    st = math.sqrt(abs(np.linalg.det(T[:2, :2])))
    if st < 0.8:                         # anti-alias before shrinking
        mov = cv2.GaussianBlur(mov, (0, 0), 0.45 / st)
    if refine:
        T = _refine(ref, mov, T)
    warp = cv2.warpAffine(mov, T[:2], (w, h), flags=cv2.INTER_LINEAR)
    mask = cv2.warpAffine(np.full(mov.shape, 255, np.uint8), T[:2], (w, h), flags=cv2.INTER_NEAREST)
    mask = cv2.erode(mask, np.ones((9, 9), np.uint8), borderValue=0) > 0
    b = int(np.clip(min(h, w) // 14, 16, v["block"]))     # smaller blocks for small images
    A, B, K = _blocks(_band(ref), b), _blocks(_band(warp), b), _blocks(mask, b).all(-1)
    a0, b0 = A - A.mean(-1, keepdims=True), B - B.mean(-1, keepdims=True)
    sa, sb = a0.std(-1), b0.std(-1)
    # evidence must come from tissue-like texture in both images, not from shared screen graphics
    na, nb = features.natural(ref, b, v["natural_limit"])[0], features.natural(warp, b, v["natural_limit"])[0]
    r_, c_ = K.shape
    valid = K & (sa > 1.2) & (sb > 1.2) & na[:r_, :c_] & nb[:r_, :c_]
    ncc = np.where(valid, (a0 * b0).mean(-1) / np.maximum(sa * sb, 1e-6), np.nan)
    out = dict(ncc=0.0, frac=0.0, blocks=int(valid.sum()), region="overlap", conflict=None)
    zone = np.ones(ref.shape, bool)
    ov = mask.mean()
    area_ref, area_mov = ref.size, mov.size
    ov_ref, ov_mov = float(ov), float(min(1.0, mask.sum() / max(st * st * area_mov, 1)))
    out["overlap_a"], out["overlap_b"] = (ov_mov, ov_ref) if swap else (ov_ref, ov_mov)
    if valid.any():
        out["ncc"], out["frac"] = float(np.nanmedian(ncc)), float((ncc[valid] > 0.5).mean())
    # partial reuse: the same test restricted to the region that the matched keypoints span
    if hull is not None and out["ncc"] < v["strong_ncc"]:
        pts = hull[1] if swap else hull[0]
        x0, y0 = np.percentile(pts, 4, axis=0) // b
        x1, y1 = np.percentile(pts, 96, axis=0) // b
        r = np.zeros_like(valid)
        r[max(0, int(y0)):int(y1) + 1, max(0, int(x0)):int(x1) + 1] = True
        vr = valid & r
        if vr.sum() >= v["strong_blocks"] and r.sum() * b * b > 0.12 * min(area_ref, area_mov * st * st):
            m = float(np.median(ncc[vr]))
            if m > out["ncc"]:
                out.update(ncc=m, frac=float((ncc[vr] > 0.5).mean()), blocks=int(vr.sum()), region="matched part")
                zone[:] = False
                zone[max(0, int(y0)) * b:(int(y1) + 1) * b, max(0, int(x0)) * b:(int(x1) + 1) * b] = True
    good = ncc[valid]
    out["local_diff"] = float((good < 0.15).mean()) if len(good) and out["ncc"] > 0.6 else None
    # The matched part alone is judged only where the images overlap in part. Two whole frames must agree as wholes.
    whole = min(out["overlap_a"], out["overlap_b"]) >= 0.7
    cr = cw = None
    if colour and colour[0] is not None and colour[1] is not None and not inverted:
        cr, cm = (colour[1], colour[0]) if swap else colour
        if st < 0.8:
            cm = cv2.GaussianBlur(cm, (0, 0), 0.45 / st)
        cw = cv2.warpAffine(cm, T[:2], (w, h), flags=cv2.INTER_LINEAR)
    out["conflict"] = conflict(ref, warp, mask if whole else mask & zone, cr, cw)
    out["ssim"] = _ssim(ref, warp, mask)
    out["M"] = np.linalg.inv(T) if swap else T
    return out


def _disagree(a, b, mask, block, floor, both=False):
    """Share of blocks with visible content whose pattern differs. None when there is too little content."""
    A, B, K = _blocks(a, block), _blocks(b, block), _blocks(mask, block).all(-1)
    a0, b0 = A - A.mean(-1, keepdims=True), B - B.mean(-1, keepdims=True)
    sa, sb = a0.std(-1), b0.std(-1)
    seen = K & ((sa > floor) & (sb > floor) if both else (sa > floor) | (sb > floor))
    if seen.sum() < 8:
        return None
    r = (a0 * b0).mean(-1) / np.maximum(sa * sb, 1e-3)
    return float((r[seen] < 0.5).mean())


def _hue(im, mask):
    """Two colour channels without the part that brightness explains, so that toning and tinting vanish."""
    f = cv2.GaussianBlur(im, (0, 0), 2.1).astype(np.float32) / 255
    g, lab = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), cv2.cvtColor(f, cv2.COLOR_BGR2Lab)
    x = np.column_stack([np.ones(g.size, np.float32), g.ravel(), g.ravel() ** 2])
    m = np.flatnonzero(mask.ravel())[::11]
    out = [(lab[..., c].ravel() - x @ np.linalg.lstsq(x[m], lab[..., c].ravel()[m], rcond=None)[0]).reshape(g.shape).astype(np.float32) for c in (1, 2)]
    return out, max(float(o[mask].std()) for o in out)


def conflict(a, b, mask, ca=None, cb=None):
    """Share of all visible marks, text and curves included, that differ between registered images.

    Agreement above looks only at tissue-like texture, so two print-outs with one layout can
    agree while every reading on them differs. This looks for that disagreement. Correlation
    within a block does not change with toning, and a copy differs only where it was annotated.
    Colour is compared as well when both images have it: activity maps drawn on one template
    brain differ in nothing else. Only marks coloured in both images count, so that coloured
    arrows added to a copy do not.
    """
    block = int(np.clip(min(a.shape) // 16, 12, 24))
    if min(a.shape) < block or mask.sum() < 500:
        return None
    out = [_disagree(*(cv2.GaussianBlur(x.astype(np.float32), (0, 0), 1.5) for x in (a, b)), mask, block, 4)]
    if ca is not None and cb is not None:
        (ha, sa), (hb, sb) = _hue(ca, mask), _hue(cb, mask)
        if min(sa, sb) >= 0.8:
            out += [_disagree(x, y, mask, block, 2.4, both=True) for x, y in zip(ha, hb)]
    out = [x for x in out if x is not None]
    return max(out) if out else None


def _ssim(a, b, mask):
    a, b = a.astype(np.float32), b.astype(np.float32)
    G = lambda x: cv2.GaussianBlur(x, (0, 0), 1.5)
    ma, mb = G(a), G(b)
    va, vb, c = G(a * a) - ma * ma, G(b * b) - mb * mb, G(a * b) - ma * mb
    s = ((2 * ma * mb + 6.5) * (2 * c + 58.5)) / ((ma * ma + mb * mb + 6.5) * (va + vb + 58.5))
    return float(s[mask].mean()) if mask.any() else 0.0


def _refine(ref, mov, T):
    """Sub-pixel affine refinement (ECC); keeps the starting model when it fails or drifts."""
    f = min(1.0, 420 / max(ref.shape))
    S = np.diag([f, f, 1.0])
    r = cv2.resize(ref, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else ref
    st = math.sqrt(abs(np.linalg.det(T[:2, :2]))) * f
    g = min(1.0, max(st, 0.05))
    m = cv2.resize(mov, None, fx=g, fy=g, interpolation=cv2.INTER_AREA) if g < 1 else mov
    G = np.diag([m.shape[1] / mov.shape[1], m.shape[0] / mov.shape[0], 1.0])
    W0 = np.linalg.inv(S @ T @ np.linalg.inv(G))[:2].astype(np.float32)  # reference grid -> moving grid
    try:
        _, W = cv2.findTransformECC(r, m, W0.copy(), cv2.MOTION_AFFINE,
                                    (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 40, 1e-5), None, 5)
    except cv2.error:
        return T
    T2 = np.linalg.inv(S) @ np.linalg.inv(np.vstack([W, [0, 0, 1]])) @ G
    h, w = mov.shape
    c = np.array([[0, w, 0, w], [0, 0, h, h], [1, 1, 1, 1]], float)
    drift = np.abs((T2 @ c - T @ c)[:2]).max()
    return T2 if np.isfinite(drift) and drift < 0.05 * max(ref.shape) else T


def describe(M, inverted) -> dict:
    """Plain-language transform taking image B to image A."""
    L = M[:2, :2]
    mir = np.linalg.det(L) < 0
    R = L @ np.diag([-1, 1]) if mir else L
    sx, sy = np.linalg.norm(R[:, 0]), np.linalg.norm(R[:, 1])
    rot = math.degrees(math.atan2(R[1, 0] - R[0, 1], R[0, 0] + R[1, 1]))
    q = round(rot / 90) * 90
    right = abs(rot - q) < 3
    q = (int(q) + 360) % 360
    p = []
    if mir:
        p.append({0: "horizontal reflection", 180: "vertical reflection"}.get(q if right else None, "reflection + rotation"))
    if right and q and not (mir and q == 180):
        p.append(f"rotation {q}°")
    elif not right:
        p.append(f"rotation {rot:.0f}°")
    if inverted:
        p.append("contrast inversion")
    return dict(mirrored=int(mir), rotation=round(rot, 1), scale=round(math.sqrt(sx * sy), 3),
                aspect=round(max(sx, sy) / max(min(sx, sy), 1e-6), 3), orientation=" + ".join(p) or "none")


def tier(n, a, v) -> str:
    """strong and review go to the reviewers; layout = shared template with different content.

    In a copy, matching points turn up all over the image. A shared form matches at a few printed marks only."""
    t = _tier(n, a, v)
    return "layout" if t != "reject" and ((a.get("conflict") or 0) > v["max_conflict"] or n < v["min_support"] * a["blocks"]) else t


def _tier(n, a, v) -> str:
    if (a["blocks"] >= v["strong_blocks"] and a["ncc"] >= v["strong_ncc"] and a["frac"] >= v["strong_frac"]
            and n >= v["strong_inliers"]):
        return "strong"
    if a["blocks"] >= v["review_blocks"] and a["ncc"] >= v["review_ncc"]:
        return "review"
    return "reject"


def compare(A, B, cfg, hint=None, hamming=None) -> dict:
    """A, B = (gray at work size, keypoints, descriptors)."""
    v = cfg["verify"]
    (ga, ka, da, *ca), (gb, kb, dB, *cb) = A, B
    colour = (ca[0] if ca else None, cb[0] if cb else None)
    best, names = None, list(features.PERM)
    if hint in names:  # the local channel already established the orientation
        names = [hint] if hamming is None else [hint] + [x for x in names if x != hint]
    for nm in names:
        m = match(ka, da, kb, dB, gb.shape[1], nm, v)
        if m and (best is None or m["n"] > best["n"]):
            best = m
        if best and best["n"] >= 4 * v["strong_inliers"]:
            break
    res = dict(tier="reject", inliers=best["n"] if best else 0, ncc=0.0, frac=0.0, blocks=0)
    tried = []
    if best and best["n"] >= v["min_inliers"]:
        inv = "invert" in best["variant"]
        hb = best["pb"]
        if "mirror" in best["variant"]:
            hb = np.column_stack([gb.shape[1] - 1 - hb[:, 0], hb[:, 1]])
        tried.append((best["n"], agree(ga, gb, best["M"], inv, v, (best["pa"], hb), colour), inv, "keypoints"))
    if (not tried or tried[0][1]["ncc"] < v["review_ncc"]) and hamming is not None \
            and hamming <= cfg["retrieval"]["hash_radius"]:
        # low-texture images: start from the whole-frame alignment that the hash implies
        ca, cb = hashing.codes(ga)[0], hashing.codes(gb)
        k = int(np.unpackbits(cb ^ ca, axis=1).sum(1).argmin())
        M = _dihedral_matrix(gb.shape, k, ga.shape)
        a = agree(ga, gb, M, False, v, None, colour)
        # without keypoint support, demand near-complete agreement in its place
        n = max(v["strong_inliers"], int(v["min_support"] * a["blocks"]) + 1) if a["ncc"] > 0.8 and a["blocks"] >= 2 * v["strong_blocks"] else 0
        tried.append((n, a, False, "whole frame"))
    if not tried:
        return res
    n, a, inv, how = max(tried, key=lambda t: t[1]["ncc"])
    d = describe(a["M"], inv)
    res.update(tier=tier(n, a, v), tier_without_conflict=_tier(n, a, v), ncc=round(a["ncc"], 4), frac=round(a["frac"], 4), blocks=a["blocks"],
               overlap_a=round(a["overlap_a"], 3), overlap_b=round(a["overlap_b"], 3), mirrored=d["mirrored"],
               inverted=int(inv), rotation=d["rotation"], scale=d["scale"], aspect=d["aspect"],
               ssim=round(a["ssim"], 4), local_diff=None if a["local_diff"] is None else round(a["local_diff"], 3),
               matrix=a["M"].tolist(), how=how, region=a["region"], conflict=None if a["conflict"] is None else round(a["conflict"], 4))
    parts = [] if d["orientation"] == "none" else [d["orientation"]]
    if min(a["overlap_a"], a["overlap_b"]) < 0.9:
        parts.append("cropping")
    if d["aspect"] > 1.05:
        parts.append("unequal scaling")
    res["transform"] = " + ".join(parts) or "none detected"
    return res


def _dihedral_matrix(sb, k, sa):
    hb, wb = sb
    M = np.eye(3)
    if k >= 4:
        M = _flip_matrix(wb)
    h, w = hb, wb
    for _ in range(k % 4):  # np.rot90 counter-clockwise: (x, y) -> (y, w-1-x)
        M = np.array([[0, 1, 0], [-1, 0, w - 1], [0, 0, 1]], float) @ M
        h, w = w, h
    return np.diag([sa[1] / w, sa[0] / h, 1.0]) @ M


def prepare(im, cfg):
    """(gray at work size, keypoints, descriptors[, the same in colour])"""
    g = imgio.gray(im)
    s, _ = imgio.fit(np.ascontiguousarray(g), cfg["work_side"], upscale_to=300)
    k, d = features.extract(s, cfg["verify"]["max_keypoints"], block=32, limit=cfg["natural_limit"])
    return (s, k, d) if im.ndim == 2 else (s, k, d, imgio.fit(np.ascontiguousarray(im), cfg["work_side"], upscale_to=300)[0])


@lru_cache(maxsize=48)
def _load(path, box):
    return prepare(imgio.crop(imgio.read(path), box), _CFG)


_CFG: dict = {}


def _init(cfg):
    global _CFG
    _CFG = cfg
    cv2.setNumThreads(1)


def _pair(job):
    a, b, pa, ba, pb, bb, hint, ham = job
    try:
        return a, b, compare(_load(pa, ba), _load(pb, bb), _CFG, hint, ham), None
    except Exception as e:  # one unreadable file must not stop the run
        return a, b, None, f"{type(e).__name__}: {e}"[:200]


COLS = ["tier", "inliers", "ncc", "frac", "blocks", "overlap_a", "overlap_b", "mirrored", "inverted", "rotation",
        "scale", "aspect", "ssim", "local_diff", "conflict", "transform", "matrix"]


CHUNK = 50_000


def run(cfg: dict, again: bool = False) -> dict:
    con, log, t0 = db.connect(cfg), logger(cfg, "verify"), time.time()
    if again:                    # same candidates, new comparison rules
        with con:
            con.execute("DELETE FROM matches")
            con.execute("UPDATE candidates SET status='pending'")
    fp = fingerprint(cfg)
    q = f"""SELECT c.*, fa.path pa, a.x ax, a.y ay, a.w aw, a.h ah, fb.path pb, b.x bx, b.y by_, b.w bw, b.h bh
           FROM (SELECT * FROM candidates WHERE status='pending' ORDER BY a, b LIMIT {CHUNK}) c
           JOIN panels a ON a.panel_id=c.a JOIN panels b ON b.panel_id=c.b
           JOIN figures fa ON fa.figure_id=a.figure_id JOIN figures fb ON fb.figure_id=b.figure_id ORDER BY c.a, c.b"""
    todo = con.execute("SELECT count(*) FROM candidates WHERE status='pending'").fetchone()[0]
    log.info("verify: %d candidate pairs pending", todo)
    ctx = mp.get_context("spawn")
    pool = ctx.Pool(cfg["workers"], _init, (cfg,)) if cfg["workers"] > 1 and todo > 100 else None
    if pool is None:
        _init(cfg)
    st, buf, bar = dict(pairs=0, strong=0, review=0, layout=0, reject=0, errors=0), [], tqdm(total=todo, desc="verify", unit="pair")

    def flush():
        with con:
            # rejected pairs keep only their scores: at full scale there are millions of them
            con.executemany(f"INSERT OR REPLACE INTO matches(a,b,config,{','.join(COLS)}) VALUES({','.join('?' * (len(COLS) + 3))})",
                            [(a, b, fp, *[None if r["tier"] == "reject" and c in ("matrix", "transform") else json.dumps(r[c]) if c == "matrix" and c in r
                                          else r.get(c) for c in COLS]) for a, b, r, _ in buf if r])
            con.executemany("UPDATE candidates SET status=? WHERE a=? AND b=?", [("done" if r else "error", a, b) for a, b, r, _ in buf])
        buf.clear()

    try:
        while True:                                   # in chunks, so that memory stays flat
            jobs = [(r["a"], r["b"], r["pa"], (r["ax"], r["ay"], r["aw"], r["ah"]), r["pb"],
                     (r["bx"], r["by_"], r["bw"], r["bh"]), r["variant"], r["hamming"]) for r in con.execute(q)]
            if not jobs:
                break
            for x in (pool.imap_unordered(_pair, jobs, chunksize=16) if pool else map(_pair, jobs)):
                st["pairs"] += 1
                if x[2]:
                    st[x[2]["tier"]] += 1
                else:
                    st["errors"] += 1
                    log.warning("pair %s-%s: %s", x[0], x[1], x[3])
                buf.append(x)
                bar.update(1)
                if len(buf) >= 500:
                    flush()
            flush()
    finally:
        bar.close()
        if pool:
            pool.terminate()
            pool.join()
    st["seconds"] = round(time.time() - t0, 1)
    st["config"] = fp
    if todo:
        db.set_meta(con, "verify_stats", st)
    log.info("verify: %s", st)
    return st
