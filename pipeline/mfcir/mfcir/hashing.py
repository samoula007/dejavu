"""Exact and perceptual hashes, evaluated over the 8 right-angle rotations/reflections."""
from __future__ import annotations
import hashlib
import cv2
import numpy as np


def dihedral(a: np.ndarray, k: int) -> np.ndarray:
    """k = 0..7: rotation by 90*(k%4) degrees counter-clockwise, after a left-right flip if k >= 4."""
    if k >= 4:
        a = a[:, ::-1]
    return np.ascontiguousarray(np.rot90(a, k % 4))


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pixel_hash(g: np.ndarray) -> str:
    """Same value for pixel-identical images in any of the 8 orientations."""
    return min(hashlib.sha1(repr(v.shape).encode() + v.tobytes()).hexdigest()
               for v in (dihedral(g, k) for k in range(8)))


def _code(s64: np.ndarray) -> np.ndarray:
    f = s64.astype(np.float32)
    c = cv2.dct(cv2.resize(f, (32, 32), interpolation=cv2.INTER_AREA))[:8, :8].copy()
    c[0, 0] = 0
    p = (c > np.median(c)).ravel()
    d = cv2.resize(f, (9, 8), interpolation=cv2.INTER_AREA)
    return np.packbits(np.concatenate([p, (d[:, 1:] > d[:, :-1]).ravel()]))


def codes(g: np.ndarray) -> np.ndarray:
    """(8, 16) uint8: 128-bit pHash+dHash code of each orientation; row 0 is as published."""
    s = cv2.resize(g, (64, 64), interpolation=cv2.INTER_AREA)
    return np.stack([_code(dihedral(s, k)) for k in range(8)])
