"""Deterministic image alterations used to measure sensitivity."""
from __future__ import annotations
import cv2
import numpy as np


def _jpeg(g, q):
    return cv2.imdecode(cv2.imencode(".jpg", g, [cv2.IMWRITE_JPEG_QUALITY, int(q)])[1], cv2.IMREAD_GRAYSCALE)


def _crop(g, area, rng):
    h, w = g.shape
    ar = float(np.exp(rng.uniform(-0.25, 0.25)))
    ch, cw = min(h, int(h * np.sqrt(area / ar))), min(w, int(w * np.sqrt(area * ar)))
    y, x = rng.integers(0, h - ch + 1), rng.integers(0, w - cw + 1)
    return g[y:y + ch, x:x + cw].copy()


def _resize(g, f):
    return cv2.resize(g, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)


def _rotate(g, deg, rng):
    h, w = g.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1)
    c, s = abs(M[0, 0]), abs(M[0, 1])
    W, H = int(h * s + w * c), int(h * c + w * s)
    M[:, 2] += (W / 2 - w / 2, H / 2 - h / 2)
    return cv2.warpAffine(g, M, (W, H), borderValue=int(rng.choice([0, 255])))


def _tone(g, rng):
    f = (g / 255.0) ** rng.uniform(0.55, 1.8)
    f = (f - 0.5) * rng.uniform(0.6, 1.5) + 0.5 + rng.uniform(-0.15, 0.15)
    return (np.clip(f, 0, 1) * 255).astype(np.uint8)


def _annotate(g, rng, n=6):
    g = g.copy()
    h, w = g.shape
    m = min(h, w)
    for _ in range(n):
        p, col = (int(rng.integers(0, w)), int(rng.integers(0, h))), int(rng.choice([0, 255]))
        kind, t = rng.integers(0, 3), max(1, m // 150)
        if kind == 0:
            a = rng.uniform(0, 2 * np.pi)
            q = (int(p[0] + 0.15 * m * np.cos(a)), int(p[1] + 0.15 * m * np.sin(a)))
            cv2.arrowedLine(g, p, q, col, t + 1, cv2.LINE_AA, tipLength=0.35)
        elif kind == 1:
            cv2.putText(g, str(rng.choice(["A", "B", "Fig 2", "L", "day 1", "*"])), p, 0, m / 300, col, t + 1, cv2.LINE_AA)
        else:
            cv2.ellipse(g, p, (m // 10, m // 14), 0, 0, 360, col, t + 1, cv2.LINE_AA)
    return g


def _montage(g, rng, others):
    """2 x 2 figure without gutters. Each tile keeps its proportions (centre-cropped to the tile shape at most 25%)."""
    s = 260

    def tile(x):
        h, w = x.shape
        f = s / (max(h, w) * 0.75) if max(h, w) * 0.75 > min(h, w) else s / min(h, w)
        y = cv2.resize(x, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
        out = np.zeros((s, s), np.uint8)
        a, b = max(0, (y.shape[0] - s) // 2), max(0, (y.shape[1] - s) // 2)
        y = y[a:a + s, b:b + s]
        c, d = (s - y.shape[0]) // 2, (s - y.shape[1]) // 2
        out[c:c + y.shape[0], d:d + y.shape[1]] = y
        return out
    tiles = [tile(x) for x in [g, *others[:3]]]
    while len(tiles) < 4:
        tiles.append(rng.integers(0, 255, (s, s), np.uint8))
    o = rng.permutation(4)
    return np.vstack([np.hstack([tiles[o[0]], tiles[o[1]]]), np.hstack([tiles[o[2]], tiles[o[3]]])])


def _republish(g, rng, flip):
    """What republication usually does at once: trim, resize, re-tone, annotate, recompress."""
    g = _crop(g, rng.uniform(0.6, 0.95), rng)
    m = max(g.shape)
    g = _annotate(_tone(_resize(g, rng.uniform(300, 700) / m), rng), rng, 3)
    if flip:
        g = g[:, ::-1].copy()
    return _jpeg(g, rng.integers(45, 90))


FAMILIES = {
    "re-encoded (JPEG 90)": lambda g, r, o: _jpeg(g, 90),
    "horizontal reflection": lambda g, r, o: g[:, ::-1].copy(),
    "vertical reflection": lambda g, r, o: g[::-1].copy(),
    "rotation 90": lambda g, r, o: np.rot90(g, int(r.choice([1, 3]))).copy(),
    "rotation 180": lambda g, r, o: np.rot90(g, 2).copy(),
    "rotation 2-15 deg": lambda g, r, o: _rotate(g, r.uniform(2, 15) * r.choice([-1, 1]), r),
    "rotation 15-75 deg": lambda g, r, o: _rotate(g, r.uniform(15, 75) * r.choice([-1, 1]), r),
    "crop to 75% area": lambda g, r, o: _crop(g, 0.75, r),
    "crop to 50% area": lambda g, r, o: _crop(g, 0.50, r),
    "crop to 25% area": lambda g, r, o: _crop(g, 0.25, r),
    "crop to 10% area": lambda g, r, o: _crop(g, 0.10, r),
    "resized to 400 px": lambda g, r, o: _resize(g, min(1, 400 / max(g.shape))),
    "resized to 200 px": lambda g, r, o: _resize(g, min(1, 200 / max(g.shape))),
    "JPEG quality 20": lambda g, r, o: _jpeg(g, 20),
    "brightness/contrast/gamma": lambda g, r, o: _tone(g, r),
    "contrast inversion": lambda g, r, o: 255 - g,
    "unequal x/y scaling": lambda g, r, o: cv2.resize(g, None, fx=r.uniform(0.78, 0.92), fy=1.0, interpolation=cv2.INTER_AREA),
    "added annotations": lambda g, r, o: _annotate(g, r),
    "inside unsplit montage": lambda g, r, o: _montage(g, r, o),
    "combined republication": lambda g, r, o: _republish(g, r, False),
    "combined + reflection": lambda g, r, o: _republish(g, r, True),
}


def make(name: str, g: np.ndarray, seed: int, others=()) -> np.ndarray:
    return np.ascontiguousarray(FAMILIES[name](g, np.random.default_rng(seed), list(others)))
