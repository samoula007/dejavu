"""Stage 2: candidate retrieval through three complementary channels.

exact : identical pixels in any of the 8 right-angle orientations
hash  : 128-bit pHash+dHash code in all 8 orientations, only for panels with few keypoints
local : RootSIFT nearest neighbours with rotation/scale-consistent voting

Each index article searches only earlier articles inside the look-back window, so every
useful pair is compared once and no other pair is compared at all.
"""
from __future__ import annotations
import hashlib, json, time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import faiss
import numpy as np
from tqdm import tqdm
from . import context, db, features
from .config import fingerprint, logger


def train_quantizer(sample: np.ndarray, n_total: int, cfg) -> faiss.Index | None:
    """Coarse cells shared by every shard, so each query descriptor is assigned to cells only once."""
    r = cfg["retrieval"]
    if n_total <= r["exact_below"]:
        return None
    nlist = int(min(65536, max(64, n_total // r["cell_size"]), len(sample) // 39 + 1))
    km = faiss.Kmeans(128, nlist, niter=8, seed=cfg["seed"] % 2 ** 31, max_points_per_centroid=64, verbose=False)
    km.train(sample.astype(np.float32))
    if nlist < 8192:
        q = faiss.IndexFlatL2(128)
    else:
        q = faiss.IndexHNSWFlat(128, 32)
        q.hnsw.efConstruction, q.hnsw.efSearch = 80, 64
    q.add(km.centroids)
    return q


class LocalIndex:
    """One memory-bounded shard of the descriptor index."""

    def __init__(self, desc, ang, lsz, owner, cfg, quantizer=None):
        r = cfg["retrieval"]
        self.ang, self.lsz, self.owner = ang, lsz.astype(np.int16), owner  # owner = panel row per descriptor
        self.k, self.nprobe, n = min(r["k"], len(desc)), r["nprobe"], len(desc)
        if quantizer is None and n > r["exact_below"]:
            rng = np.random.default_rng(cfg["seed"])
            m = min(n, 64 * min(65536, max(64, n // r["cell_size"])))
            quantizer = train_quantizer(desc[np.sort(rng.choice(n, m, replace=False))], n, cfg)
        self.q = quantizer
        if quantizer is None:
            self.ix = faiss.IndexFlatL2(128)
        else:
            self.ix = faiss.IndexIVFScalarQuantizer(quantizer, 128, quantizer.ntotal, faiss.ScalarQuantizer.QT_8bit_direct,
                                                    faiss.METRIC_L2, False)
            self.ix.is_trained = True
            self.ix.nprobe = self.nprobe
        for s in range(0, n, 500_000):
            self.ix.add(desc[s:s + 500_000].astype(np.float32))

    def search(self, x, cells=None):
        if cells is None or self.q is None:
            return self.ix.search(x, self.k)
        return self.ix.search_preassigned(x, self.k, cells.astype(np.int64), np.zeros(cells.shape, np.float32))

    def query(self, desc, ang, lsz, qrow, exclude, variants, r, cells=None):
        """Vote for target panels.

        qrow: query index per descriptor; exclude(qrow, target_row) -> bool mask of forbidden matches.
        cells: optional precomputed coarse cells, one array per variant.
        Returns arrays (query index, target row, votes, variant number).
        """
        return self.vote(self.neighbours(desc, variants, cells), ang, lsz, qrow, exclude, variants, r)

    def neighbours(self, desc, variants, cells=None):
        return [self.search(features.variant(desc, v).astype(np.float32), None if cells is None else cells[vi]) for vi, v in enumerate(variants)]

    def vote(self, near, ang, lsz, qrow, exclude, variants, r):
        """Second half of a query. Uses numpy only, so several blocks can vote at once on separate threads."""
        res = []
        for vi, v in enumerate(variants):
            D, I = near[vi]
            D = np.sqrt(np.maximum(D, 0)) / features.SCALE
            good = (I >= 0) & ((D < r["ratio"] * D[:, -1:]) | (D < r["abs_dist"]))
            qi, col = np.nonzero(good)
            if not len(qi):
                continue
            ti = I[qi, col]
            t, q = self.owner[ti].astype(np.int64), qrow[qi].astype(np.int64)
            ok = ~exclude(q, t)
            qi, ti, t, q = qi[ok], ti[ok], t[ok], q[ok]
            # one query descriptor votes at most once per target panel (its nearest match there)
            _, first = np.unique(qi.astype(np.int64) << 32 | t, return_index=True)
            qi, ti, t, q = qi[first], ti[first], t[first], q[first]
            qa = np.floor(features.variant_angle(ang[qi] / 256 * 2 * np.pi, v) / (2 * np.pi) * 256)
            da = np.mod(self.ang[ti].astype(int) - qa.astype(int), 256) // 16            # 16 bins of 22.5 deg
            ds = np.clip((self.lsz[ti] - lsz[qi].astype(np.int16) + 64) // 4, 0, 31)      # half-octave bins
            pair = q * (1 << 34) + t
            u, inv = np.unique(pair, return_inverse=True)
            votes = np.zeros(len(u), int)
            for sa in (0, 1):        # soft binning: each match also votes in the neighbouring bins
                for ss in (0, 1):
                    key = inv.astype(np.int64) * 2048 + ((da + sa) % 16) * 64 + ds + ss
                    allk = key if sa == ss == 0 else np.concatenate([allk, key])
            uk, cnt = np.unique(allk, return_counts=True)
            np.maximum.at(votes, uk // 2048, cnt)
            keep = votes >= r["min_votes"]
            res.append((u[keep] >> 34, u[keep] & ((1 << 34) - 1), votes[keep], np.full(keep.sum(), vi)))
        if not res:
            return tuple(np.zeros(0, np.int64) for _ in range(4))
        return tuple(np.concatenate(x) for x in zip(*res))


def top_per_query(q, t, votes, var, n):
    """Best variant per (query, target), then the n best targets per query."""
    o = np.lexsort((-votes, t, q))
    q, t, votes, var = q[o], t[o], votes[o], var[o]
    f = np.ones(len(q), bool)
    f[1:] = (q[1:] != q[:-1]) | (t[1:] != t[:-1])
    q, t, votes, var = q[f], t[f], votes[f], var[f]
    o = np.lexsort((-votes, q))
    q, t, votes, var = q[o], t[o], votes[o], var[o]
    start = np.searchsorted(q, q)
    ok = np.arange(len(q)) - start < n
    return q[ok], t[ok], votes[ok], var[ok]


def feature_files(con):
    return [r[0] for r in con.execute("SELECT DISTINCT featfile FROM panels WHERE featfile IS NOT NULL ORDER BY 1")]


def read_files(fdir, files):
    acc = []
    for f in files:
        with np.load(fdir / f) as z:
            acc.append({k: z[k] for k in z.files})
    return {k: np.concatenate([p[k] for p in acc]) for k in acc[0]}


def load_shards(con, cfg):
    """Yield descriptor shards that respect the memory bound."""
    fdir, files = Path(cfg["data_dir"]) / "features", feature_files(con)
    size = {f: n for f, n in con.execute("SELECT featfile, sum(n_kp) FROM panels WHERE featfile IS NOT NULL GROUP BY 1")}
    for g in group(files, size, cfg["retrieval"]["shard_descriptors"]):
        yield read_files(fdir, g)


def group(files, size, bound):
    out, n = [[]], 0
    for f in files:
        if out[-1] and n + size[f] > bound:
            out.append([])
            n = 0
        out[-1].append(f)
        n += size[f]
    return [g for g in out if g]


def _days(s) -> int:
    d = context._date(s)[0]
    return d.toordinal() if d else 0          # 0 = unknown, never excluded by date


def run(cfg: dict) -> dict:
    con, log = db.connect(cfg), logger(cfg, "retrieve")
    r, study, t0 = cfg["retrieval"], cfg["study"], time.time()
    rows = con.execute("""SELECT p.panel_id, p.article_id, p.pixhash, p.codes, p.n_kp, p.featfile, coalesce(a.pub_date, a.year) d, a.is_retracted,
                          trim(coalesce(f.caption, '')) != '' cap FROM panels p JOIN figures f USING(figure_id) LEFT JOIN articles a ON a.article_id=p.article_id WHERE p.kind='photo' ORDER BY p.panel_id""").fetchall()
    if len(rows) < 2:
        raise SystemExit("Fewer than two eligible panels: run fetch and process first.")
    pid = np.array([x["panel_id"] for x in rows], np.int64)
    arts = {a: i for i, a in enumerate(dict.fromkeys(x["article_id"] for x in rows))}
    art = np.array([arts[x["article_id"]] for x in rows], np.int64)
    day = np.array([_days(x["d"]) for x in rows], np.int64)
    gone = np.array([bool(x["is_retracted"]) for x in rows]) & bool(study["exclude_retracted"])
    bare = np.array([not x["cap"] for x in rows]) & bool(study.get("require_caption"))
    gone |= bare
    log.info("retrieve: %d panels left out because their figure has no caption", int(bare.sum()))
    within, design = r["include_within_article"], r["restrict_to_design"]
    # two months of slack: dates can still move by a few weeks when records are corrected
    span = int((study["lookback_months"] + 2) * 30.4375) if design else 10 ** 9
    start = _days(study["index_start"] + "-01") if design else 0

    def exclude(q, t):
        """q is the later panel, t the earlier one."""
        bad = (q == t) if within else (art[q] == art[t])
        both = (day[q] > 0) & (day[t] > 0)
        gap = day[q] - day[t]
        return bad | (both & ((gap < 0) | (gap > span))) | (gap == 0) & (q < t) | gone[q] | gone[t]
    asks = ~gone & ((day == 0) | (day >= start))        # only index articles look back
    log.info("retrieve: %d panels from %d articles, %d of them in the index period", len(rows), len(arts), int(asks.sum()))

    # --- exact
    groups = defaultdict(list)
    for i, x in enumerate(rows):
        groups[x["pixhash"]].append(i)
    ex = [(max(i, j, key=lambda z: (day[z], z)), min(i, j, key=lambda z: (day[z], z))) for g in groups.values() if len(g) > 1
          for i, j in ([(g[i], g[j]) for i in range(len(g)) for j in range(i + 1, len(g))] if len(g) <= 8 else [(g[0], j) for j in g[1:]])]
    ex = np.array(ex, np.int64).reshape(-1, 2)
    ex = ex[~exclude(ex[:, 0], ex[:, 1])] if len(ex) else ex

    # --- perceptual hash, 8 orientations: a safety net for panels with few keypoints
    low = np.array([(x["n_kp"] or 0) < r["hash_below_keypoints"] for x in rows])
    hq = np.flatnonzero(asks & low)
    codes = np.frombuffer(b"".join(x["codes"][:16] for x in rows), np.uint8).reshape(-1, 16)
    bi = faiss.IndexBinaryFlat(128)
    bi.add(np.ascontiguousarray(codes))
    kk, hs = min(32, len(rows)), []
    for s in tqdm(range(0, len(hq), 2000), desc="hash", unit="batch"):
        b = hq[s:s + 2000]
        c = np.frombuffer(b"".join(rows[i]["codes"] for i in b), np.uint8).reshape(-1, 16)
        D, I = bi.search(np.ascontiguousarray(c), kk)
        q = np.repeat(b, 8 * kk)
        D, I = D.ravel(), I.ravel().astype(np.int64)
        ok = (D <= r["hash_radius"]) & (I >= 0)
        q, t, d = q[ok], I[ok], D[ok]
        ok = ~exclude(q, t)
        hs.append(top_per_query(q[ok], t[ok], -d[ok].astype(int), np.zeros(ok.sum(), int), r["hash_top_n"])[:3])
    H = tuple(np.concatenate([h[i] for h in hs]) if hs else np.zeros(0, np.int64) for i in range(3))
    del codes, bi

    # --- local features: each index panel searches the earlier shards inside its window
    fdir, files, variants = Path(cfg["data_dir"]) / "features", feature_files(con), r["variants"]
    size, lo, hi, needs = defaultdict(int), {}, {}, set()
    pos = {p: i for i, p in enumerate(pid.tolist())}
    for i, x in enumerate(rows):
        f = x["featfile"]
        size[f] += x["n_kp"]
        lo[f], hi[f] = min(lo.get(f, 1 << 40), int(day[i])), max(hi.get(f, 0), int(day[i]) or 1 << 40)
        if asks[i]:
            needs.add(f)
    total, n_rows = sum(size.values()), len(rows)
    del rows                       # about 1 GB at full scale; everything needed is in arrays now
    sig = hashlib.sha256(json.dumps([files, total, n_rows, int(asks.sum()), int(gone.sum()), study, fingerprint(cfg)]).encode()).hexdigest()[:12]
    work = Path(cfg["data_dir"]) / "retrieval" / sig
    work.mkdir(parents=True, exist_ok=True)
    quant, qf = None, work / "cells.npy"
    if total > r["exact_below"]:
        if qf.exists():
            cent = np.load(qf)
        else:
            rng = np.random.default_rng(cfg["seed"])
            want = 64 * min(65536, max(64, total // r["cell_size"]))
            log.info("local: learning about %d cells", want // 64)
            smp = []
            for f in files:
                with np.load(fdir / f) as z:
                    d = z["desc"]
                smp.append(d[rng.random(len(d)) < want / total])
            quant = train_quantizer(np.concatenate(smp), total, cfg)
            cent = quant.reconstruct_n(0, quant.ntotal)
            np.save(qf, cent)
        if quant is None:
            quant = faiss.IndexFlatL2(128) if len(cent) < 8192 else faiss.IndexHNSWFlat(128, 32)
            if len(cent) >= 8192:
                quant.hnsw.efConstruction, quant.hnsw.efSearch = 80, 64
            quant.add(cent)

    def cells(f, z):
        """Coarse cells of a file's descriptors in every orientation; computed once, kept on disk."""
        if quant is None:
            return None
        p = work / f"{f[:-4]}.cells.npy"
        if p.exists():
            return np.load(p)
        c = np.stack([quant.search(features.variant(z["desc"], v).astype(np.float32), r["nprobe"])[1] for v in variants]).astype(np.uint16)
        np.save(p, c)
        return c

    shards = group(files, size, r["shard_descriptors"])
    jobs = [(n, g, f) for n, g in enumerate(shards) for f in files if f in needs
            and (min(lo[x] for x in g) <= hi[f] or min(lo[x] for x in g) == 0) and (max(hi[x] for x in g) >= lo[f] - span or lo[f] == 0)]
    bar = tqdm(total=len(jobs), desc="local", unit="block")
    threads = max(1, min(4, cfg["workers"]))
    pool = ThreadPoolExecutor(threads)
    parts = []
    for n, g in enumerate(shards):
        mine, out = [f for m, _, f in jobs if m == n], work / f"shard_{n:04d}.npz"
        if out.exists():                                  # finished before an interruption
            with np.load(out) as z:
                parts.append(tuple(z[k] for k in ("q", "t", "v", "w")))
            bar.update(len(mine))
            continue
        if not mine:
            continue
        sh = read_files(fdir, g)
        ix = LocalIndex(sh["desc"], sh["ang"], sh["lsz"], np.repeat(np.array([pos[p] for p in sh["pid"].tolist()], np.int64), sh["n"]), cfg, quant)
        del sh
        acc, wait = [], deque()
        vote = lambda near, a, l, q: top_per_query(*ix.vote(near, a, l, q, exclude, variants, r), r["top_n"])
        for f in mine:
            z = read_files(fdir, [f])
            qrow = np.repeat(np.array([pos[p] for p in z["pid"].tolist()], np.int64), z["n"])
            c, keep = cells(f, z), asks[qrow]
            near = ix.neighbours(z["desc"][keep], variants, None if c is None else c[:, keep])
            wait.append(pool.submit(vote, near, z["ang"][keep], z["lsz"][keep], qrow[keep]))
            while len(wait) > threads or (wait and f == mine[-1]):   # bounded queue keeps memory flat; order is kept
                acc.append(wait.popleft().result())
                bar.update(1)
        del ix
        p = tuple(np.concatenate(x) for x in zip(*acc))
        np.savez(out.with_suffix(".tmp.npz"), q=p[0], t=p[1], v=p[2], w=p[3])
        out.with_suffix(".tmp.npz").rename(out)
        parts.append(p)
    bar.close()
    pool.shutdown()
    L = top_per_query(*(np.concatenate(x) for x in zip(*parts)), r["top_n"]) if parts else tuple(np.zeros(0, np.int64) for _ in range(4))

    up = """INSERT INTO candidates(a,b,{0}) VALUES({1}) ON CONFLICT(a,b) DO UPDATE SET {2}"""
    key = lambda q, t: (np.minimum(pid[q], pid[t]).tolist(), np.maximum(pid[q], pid[t]).tolist())
    with con:
        con.execute("DELETE FROM candidates WHERE status='pending'")
        if len(ex):
            con.executemany(up.format("exact", "?,?,1", "exact=1"), zip(*key(ex[:, 0], ex[:, 1])))
        con.executemany(up.format("hamming", "?,?,?", "hamming=excluded.hamming"), zip(*key(H[0], H[1]), (-H[2]).tolist()))
        order = np.lexsort((np.maximum(pid[L[0]], pid[L[1]]), np.minimum(pid[L[0]], pid[L[1]])))      # in table order, so that inserts stay fast
        for s in range(0, len(order), 500_000):       # in blocks: there can be tens of millions
            q, t, v, w = (x[order[s:s + 500_000]] for x in L)
            con.executemany(up.format("votes,variant", "?,?,?,?", "votes=excluded.votes, variant=excluded.variant"),
                            zip(*key(q, t), v.tolist(), [variants[i] for i in w.tolist()]))
    nc = con.execute("SELECT count(*) FROM candidates").fetchone()[0]
    st = dict(panels=n_rows, articles=len(arts), index_panels=int(asks.sum()), exact=len(ex), hash=len(H[0]), local=len(L[0]), candidates=nc,
              candidates_per_index_panel=round(nc / max(1, int(asks.sum())), 3), descriptors=total, shards=len(shards), blocks=len(jobs),
              seconds=round(time.time() - t0, 1), config=fingerprint(cfg))
    db.set_meta(con, "retrieve_stats", st)
    log.info("retrieve: %s", st)
    return st
