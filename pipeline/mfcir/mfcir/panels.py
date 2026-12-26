"""Split compound figures at uniform gutters, and set aside non-clinical graphics.

The splitter is deliberately conservative. A missed split is recoverable, because the
local-feature channel matches a panel inside a larger figure. A wrong split is not.
"""
from __future__ import annotations
import cv2
import numpy as np


def _bands(line_ok: np.ndarray, min_len: int):
    """Runs of True of at least min_len, as (start, end)."""
    d = np.diff(np.concatenate([[0], line_ok.astype(np.int8), [0]]))
    s, e = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    return [(a, b) for a, b in zip(s, e) if b - a >= min_len]


def _segments(g: np.ndarray, axis: int, tone: str, min_gap: int):
    m = (g >= 243) if tone == "white" else (g <= 9)
    ok = m.mean(axis=1 - axis) >= 0.995
    n = g.shape[axis]
    cuts, segs, pos = _bands(ok, min_gap), [], 0
    for a, b in cuts:
        if a > pos:
            segs.append((pos, a))
        pos = b
    if pos < n:
        segs.append((pos, n))
    return segs


def split(g: np.ndarray, min_side: int = 96, depth: int = 5) -> list[tuple[int, int, int, int]]:
    """Return panel boxes (x, y, w, h) in reading order. Always returns at least one box."""
    H, W = g.shape
    gap = max(2, round(min(H, W) * 0.004))
    out: list[tuple[int, int, int, int]] = []

    def trim(x, y, w, h):
        for tone in ("white",):
            s = g[y:y + h, x:x + w]
            m = s < 243
            if not m.any():
                return None
            r, c = np.flatnonzero(m.mean(1) > 0.005), np.flatnonzero(m.mean(0) > 0.005)
            if len(r) and len(c):
                x, y, w, h = x + int(c[0]), y + int(r[0]), int(c[-1] - c[0] + 1), int(r[-1] - r[0] + 1)
        return x, y, w, h

    def rec(x, y, w, h, d):
        t = trim(x, y, w, h)
        if t is None:
            return
        x, y, w, h = t
        s = g[y:y + h, x:x + w]
        if d > 0:
            for tone in ("white", "black"):
                for axis in (0, 1):
                    segs = _segments(s, axis, tone, gap)
                    big = [q for q in segs if q[1] - q[0] >= min_side]
                    if len(big) < 2:
                        continue
                    # black gutters are ambiguous in radiology: demand comparable, substantial parts
                    if tone == "black":
                        L = [b - a for a, b in big]
                        if min(L) < 0.2 * max(L):
                            continue
                    for a, b in big:
                        rec(*((x, y + a, w, b - a) if axis == 0 else (x + a, y, b - a, h)), d - 1)
                    return
        out.append((x, y, w, h))

    rec(0, 0, W, H, depth)
    out = [tuple(int(v) for v in b) for b in out]  # plain ints: SQLite stores numpy integers as raw bytes
    keep = [b for b in out if min(b[2], b[3]) >= min_side]
    return keep or [(0, 0, W, H)]


def triage(img: np.ndarray, min_side: int) -> str:
    """photo = eligible clinical-type image; graphic = chart/diagram/table; small; blank."""
    h, w = img.shape[:2]
    if min(h, w) < min_side:
        return "small"
    g = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if g.std() < 6:
        return "blank"
    s = cv2.resize(g, (256, 256), interpolation=cv2.INTER_NEAREST)
    white = float((s >= 243).mean())
    mid = float(((s > 25) & (s < 235)).mean())
    # flat areas dominate charts and diagrams; tissue and scans have fine tonal variation
    lap = np.abs(cv2.Laplacian(s, cv2.CV_16S))
    flat = float((lap == 0).mean())
    if (white > 0.60 and mid < 0.25) or (flat > 0.80 and white > 0.25):
        return "graphic"
    return "photo"
