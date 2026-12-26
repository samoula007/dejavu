"""Faster forms of mfcir's splitting, triage and pixel hash with identical results (checked by running this file on real figures)."""
import common, hashlib, cv2, numpy as np
from mfcir import hashing, panels
_old = dict(split=panels.split, triage=panels.triage, pixel_hash=hashing.pixel_hash)


def pixel_hash(g):
    out = []; f = g
    for flip in (0, 1):
        f = cv2.flip(g, 1) if flip else g
        for r in (None, cv2.ROTATE_90_COUNTERCLOCKWISE, cv2.ROTATE_180, cv2.ROTATE_90_CLOCKWISE):
            v = f if r is None else cv2.rotate(f, r); h = hashlib.sha1(repr(v.shape).encode(), usedforsecurity=False); h.update(np.ascontiguousarray(v)); out.append(h.hexdigest())
    return min(out)


def _count(m, axis): return cv2.reduce(m, axis, cv2.REDUCE_SUM, dtype=cv2.CV_32S).ravel() // 255      # set pixels per column (0) or row (1)


def _segments(g, axis, tone, min_gap):
    m = cv2.compare(g, 243, cv2.CMP_GE) if tone == "white" else cv2.compare(g, 9, cv2.CMP_LE); ok = _count(m, 1 - axis) / g.shape[1 - axis] >= 0.995; n = g.shape[axis]; segs, pos = [], 0
    for a, b in panels._bands(ok, min_gap):
        if a > pos: segs.append((pos, a))
        pos = b
    if pos < n: segs.append((pos, n))
    return segs


def split(g, min_side=96, depth=5):
    H, W = g.shape; gap = max(2, round(min(H, W) * 0.004)); out = []
    def rec(x, y, w, h, d):
        m = cv2.compare(g[y:y + h, x:x + w], 243, cv2.CMP_LT); r, c = _count(m, 1), _count(m, 0)
        if not r.any(): return
        r, c = np.flatnonzero(r / w > 0.005), np.flatnonzero(c / h > 0.005)
        if len(r) and len(c): x, y, w, h = x + int(c[0]), y + int(r[0]), int(c[-1] - c[0] + 1), int(r[-1] - r[0] + 1)
        s = g[y:y + h, x:x + w]
        if d > 0:
            for tone in ("white", "black"):
                for axis in (0, 1):
                    big = [q for q in _segments(s, axis, tone, gap) if q[1] - q[0] >= min_side]
                    if len(big) < 2: continue
                    if tone == "black":
                        L = [b - a for a, b in big]
                        if min(L) < 0.2 * max(L): continue
                    for a, b in big: rec(*((x, y + a, w, b - a) if axis == 0 else (x + a, y, b - a, h)), d - 1)
                    return
        out.append((x, y, w, h))
    rec(0, 0, W, H, depth); out = [tuple(int(v) for v in b) for b in out]
    return [b for b in out if min(b[2], b[3]) >= min_side] or [(0, 0, W, H)]


def triage(img, min_side):
    h, w = img.shape[:2]
    if min(h, w) < min_side: return "small"
    g = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if cv2.meanStdDev(g)[1][0, 0] < 6: return "blank"
    s = cv2.resize(g, (256, 256), interpolation=cv2.INTER_NEAREST); hist = cv2.calcHist([s], [0], None, [256], [0, 256]).ravel(); white = float(hist[243:].sum()) / 65536
    if white > 0.25:
        flat = 1 - cv2.countNonZero(cv2.convertScaleAbs(cv2.Laplacian(s, cv2.CV_16S))) / 65536
        if (white > 0.60 and float(hist[26:235].sum()) / 65536 < 0.25) or flat > 0.80: return "graphic"
    return "photo"


def use(): panels.split, panels.triage, hashing.pixel_hash = split, triage, pixel_hash


if __name__ == "__main__":
    import sys, time, random, sqlite3
    from pathlib import Path
    from concurrent.futures import ProcessPoolExecutor
    from mfcir import imgio
    def one(p):
        cv2.setNumThreads(1)
        try: im = imgio.read(p)
        except Exception: return 0, 0, 0., 0.
        g = np.ascontiguousarray(imgio.gray(im)); t = time.thread_time(); B = _old["split"](g, 96); K = [(_old["triage"](imgio.crop(im, b), 96), _old["pixel_hash"](np.ascontiguousarray(imgio.crop(g, b)))) for b in B]; t1 = time.thread_time() - t
        t = time.thread_time(); B2 = split(g, 96); K2 = [(triage(imgio.crop(im, b), 96), pixel_hash(np.ascontiguousarray(imgio.crop(g, b)))) for b in B2]; return len(B), int(B != B2 or K != K2), t1, time.thread_time() - t
    c = sqlite3.connect(f"file:{sys.argv[1]}/mfcir.sqlite?mode=ro", uri=True); P = [r[0] for r in c.execute("SELECT path FROM figures WHERE status='done' LIMIT 200000")]; random.Random(2).shuffle(P)
    with ProcessPoolExecutor(6) as ex: R = list(ex.map(one, P[:int(sys.argv[2])], chunksize=20))
    print("figures", len(R), "panels", sum(r[0] for r in R), "DIFFERENT", sum(r[1] for r in R), "old ms", round(sum(r[2] for r in R) / len(R) * 1000, 2), "new ms", round(sum(r[3] for r in R) / len(R) * 1000, 2))
