"""RootSIFT features with closed-form mirrored and contrast-inverted descriptors.

SIFT is rotation- and scale-invariant but not reflection-invariant. In the keypoint's own
frame a reflection reverses the spatial rows and negates the orientation bins, and a
contrast inversion turns the frame by 180 degrees. Both are permutations of the 128 values,
so the index stores each image once and queries are expanded instead (tests/test_features.py
checks this against real detection on flipped and inverted images).
"""
from __future__ import annotations
from functools import lru_cache
import cv2
import numpy as np

_I = np.arange(128).reshape(4, 4, 8)
_NEG = (8 - np.arange(8)) % 8
PERM = {
    "orig": _I.ravel(),
    "mirror": _I[::-1][:, :, _NEG].ravel(),
    "invert": _I[::-1, ::-1].ravel(),
}
PERM["mirror_invert"] = PERM["mirror"][PERM["invert"]]
SCALE = 512.0  # RootSIFT values are stored as uint8(value * SCALE)


@lru_cache(maxsize=4)
def _sift(n, contrast=0.015):
    return cv2.SIFT_create(nfeatures=n, contrastThreshold=contrast, edgeThreshold=12)


def natural(g: np.ndarray, b: int, limit: float) -> tuple[np.ndarray, np.ndarray]:
    """Per block: (is natural texture, spread).

    Screen text, tables, rulers and ECG paper are thin marks on a flat background, so most
    pixels sit almost exactly at the block median. Tissue has tonal variation everywhere.
    The test is relative to each block's own contrast, so toning does not change it.
    """
    h, w = max(1, g.shape[0] // b), max(1, g.shape[1] // b)
    x = g[:h * b, :w * b]
    if x.shape[0] < b or x.shape[1] < b:
        return np.ones((h, w), bool), np.zeros((h, w), np.float32)
    x = x.reshape(h, b, w, b).swapaxes(1, 2).reshape(h, w, -1).astype(np.float32)
    sd = x.std(-1)
    med = np.median(x, -1, keepdims=True)
    return (np.abs(x - med) < 0.25 * sd[..., None] + 0.5).mean(-1) < limit, sd


def root(d: np.ndarray) -> np.ndarray:
    d = np.sqrt(d / np.maximum(d.sum(1, keepdims=True), 1e-6))
    return np.clip(np.rint(d * SCALE), 0, 255).astype(np.uint8)


def variant(desc: np.ndarray, name: str) -> np.ndarray:
    return desc[:, PERM[name]]


def variant_angle(ang: np.ndarray, name: str) -> np.ndarray:
    """Keypoint angle (radians) after the image is mirrored left-right and/or inverted."""
    a = ang
    if "mirror" in name:
        a = np.pi - a
    if "invert" in name:
        a = a + np.pi
    return np.mod(a, 2 * np.pi)


def extract(g: np.ndarray, n: int, balance: int = 0, block: int = 0, limit: float = 0.45):
    """Return keypoints (N,4: x, y, size, angle in radians) and uint8 RootSIFT (N,128)."""
    m = n * 4 if balance else n
    k, d = _sift(m).detectAndCompute(g, None)
    if len(k) < min(150, n):  # smooth images (some radiographs, ultrasound): accept fainter keypoints
        k, d = _sift(m, 0.004).detectAndCompute(g, None)
    if not k:
        return np.zeros((0, 4), np.float32), np.zeros((0, 128), np.uint8)
    p = np.array([(q.pt[0], q.pt[1], q.size, np.deg2rad(q.angle), q.response) for q in k], np.float32)
    h, w = g.shape
    ok = (p[:, 0] > 3) & (p[:, 1] > 3) & (p[:, 0] < w - 4) & (p[:, 1] < h - 4)
    if block:                                   # ignore keypoints on text, rulers and other overlays
        nat = natural(g, block, limit)[0]
        ok &= nat[np.minimum((p[:, 1] // block).astype(int), nat.shape[0] - 1), np.minimum((p[:, 0] // block).astype(int), nat.shape[1] - 1)]
    p, d = p[ok], d[ok]
    if balance and len(p) > n:  # spread keypoints over the image and over scales, so that a crop or a
        #                         reduced copy keeps some of them
        band = np.digitize(p[:, 2], np.quantile(p[:, 2], [1 / 3, 2 / 3]))
        cell = (np.minimum(p[:, 1] * balance // h, balance - 1) * balance
                + np.minimum(p[:, 0] * balance // w, balance - 1)).astype(int) * 3 + band
        order = np.argsort(-p[:, 4], kind="stable")
        rank = np.empty(len(p), int)
        seen = np.zeros(balance * balance * 3, int)
        for i in order:
            rank[i] = seen[cell[i]]
            seen[cell[i]] += 1
        sel = np.lexsort((-p[:, 4], rank))[:n]
        p, d = p[sel], d[sel]
    return p[:, :4], root(d)
