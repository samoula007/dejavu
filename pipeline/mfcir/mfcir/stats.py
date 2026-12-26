"""Interval estimates and agreement statistics used in the reports."""
from __future__ import annotations
import math
import numpy as np


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (0.0 if k == 0 else max(0.0, c - h), 1.0 if k == n else min(1.0, c + h))


def kappa(a, b) -> float:
    a, b = list(a), list(b)
    n = len(a)
    if not n:
        return float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in set(a) | set(b))
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def kappa_ci(a, b, groups=None, reps: int = 2000, seed: int = 1) -> tuple[float, float]:
    """Percentile bootstrap; resamples whole groups (duplication clusters) when given."""
    a, b = np.asarray(a, object), np.asarray(b, object)
    g = np.arange(len(a)) if groups is None else np.asarray(groups)
    ids = [np.flatnonzero(g == u) for u in np.unique(g)]
    if len(ids) < 2:
        return (float("nan"), float("nan"))
    rng, out = np.random.default_rng(seed), []
    for _ in range(reps):
        ix = np.concatenate([ids[i] for i in rng.integers(0, len(ids), len(ids))])
        out.append(kappa(a[ix], b[ix]))
    return tuple(float(x) for x in np.nanpercentile(out, [2.5, 97.5]))


def fmt(k: int, n: int) -> str:
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({100 * k / n:.1f}%, 95% CI {100 * lo:.1f}-{100 * hi:.1f})" if n else "0/0"
