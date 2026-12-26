"""Download every pending article with many processes and threads. Resumable: finished articles are skipped. XML is parsed, stored, then dropped (it can be fetched again)."""
import common, sys, time, os, multiprocessing as mp
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from mfcir import config, db, net, pmc
from mfcir.config import logger


import urllib3
_H = urllib3.PoolManager(num_pools=4, maxsize=96, retries=False, timeout=60, headers={"User-Agent": net.UA})
class _R:
    def __init__(self, r): self.content, self.headers, self.status_code = r.data, r.headers, r.status


def _get(url, params=None, tries=6, **k):
    """net.get for the bucket without the overhead of requests: same retries, same NotFound."""
    import random
    if params: url += "?" + "&".join(f"{a}={urllib3.util.url._encode_invalid_chars(str(b), urllib3.util.url._UNRESERVED_CHARS)}" for a, b in params.items())
    for i in range(tries):
        try: r = _H.request("GET", url)
        except urllib3.exceptions.HTTPError:
            if i == tries - 1: raise
            time.sleep(min(2 ** i + random.random(), 60)); continue
        if r.status in (403, 404): raise net.NotFound(f"HTTP {r.status} for {url}")
        if r.status == 200: return _R(r)
        time.sleep(min(float(r.headers.get("Retry-After") or 0) or 2 ** i + random.random(), 120))
    raise ConnectionError(f"gave up after {tries} tries: {url}")


def _download(url, dest, size=None, checksum=None, progress=None):
    """Whole file in memory (figures are small), size and MD5 checked, then written under its final name."""
    import hashlib
    dest = Path(dest)
    if dest.exists() and (size is None or dest.stat().st_size == size): return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(4):
        d = _get(url).content
        if (size is None or len(d) == size) and (not checksum or hashlib.md5(d).hexdigest() == checksum):
            t = dest.with_name(dest.name + ".part"); t.write_bytes(d); t.rename(dest); return dest
    raise IOError(f"could not download {url}")


def _one(a):
    p, root = a; d = Path(root) / p
    try: r = pmc.fetch_one(p, Path(root))
    except net.NotFound as e: r = dict(status="not_in_bucket", note=str(e))
    except Exception as e: r = dict(status="error", note=f"{type(e).__name__}: {e}"[:300])
    if d.exists():
        for f in d.iterdir():
            if f.suffix in (".xml", ".json"): f.unlink()
    r["bytes"] = sum(os.path.getsize(f["path"]) for f in r.get("figs", [])); return p, r


_T = None
def _chunk(job):
    global _T
    if _T is None: _T = ThreadPoolExecutor(job[2]); net.get, net.download = _get, _download
    return list(_T.map(_one, [(p, job[1]) for p in job[0]]))


def run(cfg, procs=None, threads=48, limit=0, floor_gb=15):
    import shutil
    con, log, t0 = db.connect(cfg), logger(cfg, "fetch"), time.time(); root = os.environ.get("ORIGINALS") or str(Path(cfg["data_dir"]) / "originals"); Path(root).mkdir(parents=True, exist_ok=True); procs = procs or cfg["workers"]
    ids = [r[0] for r in con.execute("SELECT article_id FROM articles WHERE source='pmc' AND status IN('pending','error') ORDER BY year, article_id" + (f" LIMIT {int(limit)}" if limit else ""))]; jobs = [(ids[i:i + 48], root, threads) for i in range(0, len(ids), 48)]; st, by, last, busy = Counter(), 0, t0, 0.
    with mp.get_context("spawn").Pool(procs) as pool:
        for L in pool.imap(_chunk, jobs):
            t = time.time()
            with con:
                for p, r in L: pmc.store(con, p, r); con.execute("UPDATE articles SET body=NULL WHERE article_id=?", (p,)); st[r["status"]] += 1; by += r["bytes"]
            busy += time.time() - t
            if time.time() - last > 20: last = time.time(); n = sum(st.values()); log.info("fetch: %d/%d  %.0f/s  %.1f GB", n, len(ids), n / (last - t0), by / 1e9)
            if shutil.disk_usage(root).free < floor_gb * 1e9: raise SystemExit("disk almost full: stopped before filling it; run again after making room")
        pool.close(); pool.join()
    n, s = len(ids), time.time() - t0; out = dict(articles=n, status=dict(st), GB=round(by / 1e9, 3), seconds=round(s, 1), per_second=round(n / s, 1), store_seconds=round(busy, 1), cpu_seconds=round(sum(os.times()[:4]), 1), MB_per_second=round(by / 1e6 / s, 1)); log.info("fetch_many: %s", out); return out


if __name__ == "__main__":
    cfg = config.load(data_dir=sys.argv[1]); cfg["workers"] = int(os.environ.get("WORKERS", 9)); a = sys.argv[2:]; print(run(cfg, limit=int(a[0]) if a else 0, threads=int(a[1]) if len(a) > 1 else 48))
