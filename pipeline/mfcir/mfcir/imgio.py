"""Image decoding. Originals are only ever read, never rewritten."""
from __future__ import annotations
import io
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".tif", ".tiff", ".bmp"}


class ImageError(ValueError):
    pass


def decode(data: bytes, max_mp: float = 120) -> np.ndarray:
    """Return an 8-bit gray (H,W) or BGR (H,W,3) array. Embedded EXIF rotation is ignored."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
            if w * h > max_mp * 1e6:
                raise ImageError(f"too large: {w}x{h}")
            fmt = im.format
            if fmt in ("GIF", "TIFF") or im.mode in ("P", "CMYK", "LA", "PA"):
                im.seek(0)
                if im.mode.startswith("I") or im.mode == "F":
                    arr = np.asarray(im, dtype=np.float32)
                else:
                    im = im.convert("RGBA") if im.mode in ("P", "LA", "PA") else im.convert("RGB")
                    arr = np.asarray(im)
                    arr = arr[..., [2, 1, 0, 3]] if arr.shape[2] == 4 else arr[..., ::-1]
            else:
                arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
                if arr is None:
                    arr = np.asarray(im.convert("RGB"))[..., ::-1]
    except ImageError:
        raise
    except Exception as e:  # corrupt or unsupported file
        raise ImageError(f"undecodable: {type(e).__name__}") from e
    if arr.dtype != np.uint8:
        a = arr.astype(np.float32)
        lo, hi = float(np.nanmin(a)), float(np.nanmax(a))
        arr = ((np.nan_to_num(a) - lo) / max(hi - lo, 1e-6) * 255).astype(np.uint8)
    if arr.ndim == 3 and arr.shape[2] == 4:  # composite transparency on white
        al = arr[..., 3:4].astype(np.float32) / 255
        arr = (arr[..., :3] * al + 255 * (1 - al)).astype(np.uint8)
    if arr.ndim == 3 and arr.shape[2] == 1:
        arr = arr[..., 0]
    return np.ascontiguousarray(arr)


def read(path: str | Path, max_mp: float = 120) -> np.ndarray:
    return decode(Path(path).read_bytes(), max_mp)


def gray(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def fit(img: np.ndarray, side: int, upscale_to: int = 0) -> tuple[np.ndarray, float]:
    """Shrink so the longest side is <= side; optionally enlarge very small images."""
    h, w = img.shape[:2]
    m = max(h, w)
    f = side / m if m > side else (min(upscale_to / m, 2.0) if upscale_to and m < upscale_to else 1.0)
    if abs(f - 1) < 1e-6:
        return img, 1.0
    size = (max(1, round(w * f)), max(1, round(h * f)))
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC), f


def crop(img: np.ndarray, box) -> np.ndarray:
    x, y, w, h = box
    return img[y:y + h, x:x + w]
