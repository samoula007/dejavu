"""Figures of finished years, moved into one large file per year on the network drive to free local disk, and read back from there.
packs.py pack DIR PACK_DIR YEAR... | packs.py unpack DIR PACK_DIR"""
import common, sys, os, sqlite3, hashlib, random
from pathlib import Path
_c = {}
def lookup(path):
    d = os.environ.get("PACKS")
    if not d: return None
    k = os.getpid()
    if k not in _c: _c.clear(); _c[k] = sqlite3.connect(f"file:{d}/index.sqlite?mode=ro", uri=True, timeout=60)
    return _c[k].execute("SELECT pack,off,len FROM f WHERE path=?", (str(path),)).fetchone()
def read(path):
    r = lookup(path)
    if not r: raise FileNotFoundError(path)
    with open(r[0], "rb") as f: f.seek(r[1]); return f.read(r[2])
def use():
    """mfcir.imgio.read falls back to the packs when a figure is not on the local disk."""
    from mfcir import imgio
    imgio.read = lambda path, max_mp=120: imgio.decode(Path(path).read_bytes() if os.path.exists(path) else read(path), max_mp)
def pack(D, P, year):
    P = Path(P); P.mkdir(parents=True, exist_ok=True); ix = sqlite3.connect(P / "index.sqlite", timeout=60); ix.execute("CREATE TABLE IF NOT EXISTS f(path TEXT PRIMARY KEY, pack TEXT, off INTEGER, len INTEGER)"); c = sqlite3.connect(f"file:{D}/mfcir.sqlite?mode=ro", uri=True, timeout=60)
    if c.execute("SELECT count(*) FROM figures f JOIN articles a USING(article_id) WHERE a.year=? AND f.status='pending'", (year,)).fetchone()[0]: raise SystemExit(f"{year} is not finished")
    L = [r[0] for r in c.execute("SELECT DISTINCT path FROM figures f JOIN articles a USING(article_id) WHERE a.year=? ORDER BY path", (year,)) if os.path.exists(r[0]) and not r[0].startswith("/workspace")]; out = P / f"{year}_{len(list(P.glob(f'{year}_*.bin')))}.bin"; rows, off = [], 0
    with open(out, "wb", buffering=1 << 24) as f:
        for p in L: d = open(p, "rb").read(); f.write(d); rows.append((p, str(out), off, len(d))); off += len(d)
        f.flush(); os.fsync(f.fileno())
    assert out.stat().st_size == off
    with ix: ix.executemany("INSERT OR REPLACE INTO f VALUES(?,?,?,?)", rows)
    with open(out, "rb") as f:
        for p, _, o, n in random.sample(rows, min(300, len(rows))): f.seek(o); assert hashlib.md5(f.read(n)).digest() == hashlib.md5(open(p, "rb").read()).digest(), p
    for p in L: os.unlink(p)
    print("packed", year, len(L), "figures", round(off / 1e9, 2), "GB", flush=True)
def unpack(P):
    ix = sqlite3.connect(f"file:{P}/index.sqlite?mode=ro", uri=True); n = 0
    for b, in ix.execute("SELECT DISTINCT pack FROM f ORDER BY pack").fetchall():
        with open(b, "rb", buffering=1 << 24) as f:
            for p, o, k in ix.execute("SELECT path,off,len FROM f WHERE pack=? ORDER BY off", (b,)).fetchall():
                f.seek(o); d = f.read(k)
                if not os.path.exists(p): os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(d); n += 1
    print("unpacked", n)
if __name__ == "__main__":
    if sys.argv[1] == "pack": [pack(sys.argv[2], sys.argv[3], int(y)) for y in sys.argv[4:]]
    elif sys.argv[1] == "tar":      # paths on stdin -> tar stream on stdout, from local disk or packs
        import tarfile, io
        from concurrent.futures import ThreadPoolExecutor
        os.environ["PACKS"] = sys.argv[3]
        def one(p):
            if os.path.exists(p): return p, open(p, "rb").read()
            c = sqlite3.connect(f"file:{sys.argv[3]}/index.sqlite?mode=ro", uri=True, timeout=60); r = c.execute("SELECT pack,off,len FROM f WHERE path=?", (p,)).fetchone(); c.close(); f = open(r[0], "rb"); f.seek(r[1]); return p, f.read(r[2])
        with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as t, ThreadPoolExecutor(8) as ex:
            for p, d in ex.map(one, sys.stdin.read().split("\n")[:-1]): i = tarfile.TarInfo(p.lstrip("/")); i.size = len(d); t.addfile(i, io.BytesIO(d))
    else: unpack(sys.argv[3])
