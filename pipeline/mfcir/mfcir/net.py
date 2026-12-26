"""HTTP with retries, politeness and resumable downloads."""
from __future__ import annotations
import hashlib, os, random, threading, time
from pathlib import Path
import requests

UA = "MedForensics-CIR/0.1 (academic research; contact: {})"
_local = threading.local()


class NotFound(Exception):
    pass


def session(contact: str = "not provided") -> requests.Session:
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
        _local.s.headers["User-Agent"] = UA.format(os.environ.get("MFCIR_CONTACT", contact))
    return _local.s


def get(url, params=None, tries=6, timeout=60, stream=False, headers=None):
    for i in range(tries):
        try:
            r = session().get(url, params=params, timeout=timeout, stream=stream, headers=headers)
            if r.status_code in (403, 404):
                raise NotFound(f"HTTP {r.status_code} for {url}")
            if r.status_code == 429 or r.status_code >= 500:
                wait = float(r.headers.get("Retry-After") or 0) or 2 ** i + random.random()
                time.sleep(min(wait, 120))
                continue
            r.raise_for_status()
            return r
        except (requests.ConnectionError, requests.Timeout):
            if i == tries - 1:
                raise
            time.sleep(min(2 ** i + random.random(), 60))
    raise requests.ConnectionError(f"gave up after {tries} tries: {url}")


def md5(path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def download(url: str, dest: Path, size: int | None = None, checksum: str | None = None, progress=None) -> Path:
    """Resume a partial file with a Range request; verify size and MD5; then rename into place."""
    dest = Path(dest)
    if dest.exists() and (size is None or dest.stat().st_size == size):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    for attempt in range(8):
        have = part.stat().st_size if part.exists() else 0
        if size and have > size:
            part.unlink()
            have = 0
        if not (size and have == size):
            try:
                r = get(url, stream=True, headers={"Range": f"bytes={have}-"} if have else None)
                if have and r.status_code != 206:
                    have = 0
                with open(part, "ab" if have else "wb") as f:
                    for b in r.iter_content(1 << 18):
                        f.write(b)
                        if progress:
                            progress(len(b))
            except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError):
                time.sleep(min(2 ** attempt, 60))
                continue
        if size and part.stat().st_size != size:
            continue
        if checksum and md5(part) != checksum:
            part.unlink()
            continue
        part.rename(dest)
        return dest
    raise IOError(f"could not download {url}")
