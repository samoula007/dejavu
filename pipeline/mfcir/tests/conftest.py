import sys
from pathlib import Path
import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mfcir import config  # noqa: E402


def scan(seed, h=420, w=500):
    """Synthetic scan-like picture: broad anatomy plus fine texture. Used only for software tests."""
    r = np.random.default_rng(seed)
    z = sum(a * cv2.GaussianBlur(r.standard_normal((h, w)).astype(np.float32), (0, 0), s) * s for s, a in ((1.5, 0.5), (4, 1), (14, 2), (45, 4)))
    y, x = np.mgrid[0:h, 0:w]
    m = ((x - w / 2) / (w * 0.46)) ** 2 + ((y - h / 2) / (h * 0.46)) ** 2 < 1
    z = (z - z.mean()) / z.std() * 42 + 125
    return np.where(m, np.clip(z, 12, 250), 4).astype(np.uint8)


@pytest.fixture
def cfg(tmp_path):
    c = config.load(data_dir=str(tmp_path / "data"))
    c["workers"] = 1
    return c


@pytest.fixture(scope="session")
def make_scan():
    return scan
