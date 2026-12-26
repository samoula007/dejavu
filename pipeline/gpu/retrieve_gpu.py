"""Stage 2 on the GPU. Same shards, neighbours, thresholds, votes and limits as mfcir.retrieve; cells are found by exact arithmetic instead of HNSW."""
import common, hashlib, json, os, time
from collections import defaultdict, OrderedDict
from pathlib import Path
import faiss, numpy as np, torch
from tqdm import tqdm
from mfcir import db, features
from mfcir.config import fingerprint, logger
from mfcir.retrieve import _days, feature_files, group, read_files, top_per_query
from glib import L as lib
cu = "cuda"; torch.backends.cuda.matmul.allow_tf32 = True; P = lambda t: t.data_ptr(); BIG = 0xffffffff


def interleave(d, rows):
    """d[rows] (rows < 0: padding) stored 32 vectors at a time, word by word, so that a warp reads one contiguous line."""
    out = torch.empty((len(rows), 128), dtype=torch.uint8, device=cu)
    for s in range(0, len(rows), 1 << 21): x = d[rows[s:s + (1 << 21)].clamp(min=0)].view(torch.int32).view(-1, 32, 32).transpose(1, 2).contiguous(); out[s:s + len(x) * 32] = x.view(-1, 32).contiguous().view(torch.uint8)
    return out


def lists(cell, n):
    """Inverted lists padded to 32: (row of each slot or -1, start of each list, its length)."""
    cnt = torch.bincount(cell, minlength=n); pad = (cnt + 31) // 32 * 32; off = torch.zeros(n, dtype=torch.int64, device=cu); off[1:] = torch.cumsum(pad, 0)[:-1]; o = torch.argsort(cell, stable=True); beg = torch.cumsum(cnt, 0) - cnt
    rows = torch.full((int(pad.sum()),), -1, dtype=torch.int64, device=cu); rows[off[cell[o]] + torch.arange(len(o), device=cu) - beg[cell[o]]] = o; return rows, off, cnt.int()


def scan(ix, Q, probes, K):
    """Top-K squared distances (uint32 kept in int64) and slots over the listed cells. ix = (interleaved vectors, starts, lengths)."""
    n = len(Q); dist = torch.full((n, K), -1, dtype=torch.int32, device=cu); idx = torch.full((n, K), -1, dtype=torch.int32, device=cu)     # -1 = 0xffffffff
    for j in range(probes.shape[1]):
        c = probes[:, j].int().contiguous(); o = torch.argsort(c).int(); assert lib.g_scan(P(ix[0]), P(ix[1]), P(ix[2]), P(Q), P(c), P(o), n, K, P(dist), P(idx)) == 0
    torch.cuda.synchronize(); return dist.long() & BIG, idx.long()


def nearest(x, c, k, step=8192):
    """Exact k nearest rows of c (float) for x (uint8)."""
    c2 = (c * c).sum(1); out = []
    for s in range(0, len(x), step): z = torch.addmm(c2, x[s:s + step].float(), c.T, alpha=-2); out.append(z.min(1, keepdim=True)[1] if k == 1 else torch.topk(z, k, 1, largest=False)[1])
    return torch.cat(out)


def kmeans(x, k, it, seed):
    g = torch.Generator(cu).manual_seed(seed); c = x[torch.randperm(len(x), generator=g, device=cu)[:k]].float()
    for _ in range(it):
        a = nearest(x, c, 1, 16384)[:, 0]; n = torch.bincount(a, minlength=k).float(); s = torch.zeros_like(c)
        for i in range(0, len(x), 1 << 20): s.index_add_(0, a[i:i + (1 << 20)], x[i:i + (1 << 20)].float())
        e = n == 0; c = s / n.clamp(min=1)[:, None]; c[e] = x[torch.randint(len(x), (int(e.sum()),), generator=g, device=cu)].float()
    return c


class Cells:
    """Coarse quantizer: centroids stored as uint8, found through 256 groups of centroids once there are many."""
    def __init__(self, c, seed=1, groups=256, probe=32):
        self.n = len(c); c = c.round().clamp(0, 255).byte(); self.two = self.n >= 4096; self.probe = probe
        if self.two:
            self.top = kmeans(c, groups, 12, seed); g = nearest(c, self.top, 1)[:, 0]
        else: g, groups = torch.zeros(self.n, dtype=torch.int64, device=cu), 1
        self.perm, off, cnt = lists(g, groups); self.ix = (interleave(c, self.perm), off, cnt); self.raw = c
    def find(self, x, k):
        out = []
        for s in range(0, len(x), 1 << 21):
            q = x[s:s + (1 << 21)].contiguous(); pr = nearest(q, self.top, self.probe, 1 << 18) if self.two else torch.zeros((len(q), 1), dtype=torch.int64, device=cu)
            d, i = scan(self.ix, q, pr, min(k, 32)); o = torch.argsort(d, 1)[:, :k]; out.append(self.perm[torch.gather(i, 1, o).clamp(min=0)])
        return torch.cat(out)


def run(cfg, upto=None):
    """upto: search only the papers through that (finished) year and keep the answers; a later full run reuses them if those years have not changed."""
    con, log, t0 = db.connect(cfg), logger(cfg, "retrieve"), time.time(); r, study = dict(cfg["retrieval"]), cfg["study"]; r["min_votes"] -= int(os.environ.get("VOTE_MARGIN", 2)); r["top_n"] += int(os.environ.get("TOP_MARGIN", 15))      # safety margin: borderline candidates still reach the original decision code
    clock = defaultdict(float)
    rows = con.execute("SELECT p.panel_id, p.article_id, p.pixhash, p.codes, p.n_kp, p.featfile, coalesce(a.pub_date, a.year) d, a.is_retracted, a.year yr, trim(coalesce(f.caption, '')) != '' cap FROM panels p JOIN figures f USING(figure_id) LEFT JOIN articles a ON a.article_id=p.article_id WHERE p.kind='photo' AND coalesce(a.year, 0)<=? ORDER BY p.panel_id", (upto or 9999,)).fetchall()
    pid = np.array([x["panel_id"] for x in rows], np.int64); arts = {a: i for i, a in enumerate(dict.fromkeys(x["article_id"] for x in rows))}; art = np.array([arts[x["article_id"]] for x in rows], np.int64)
    day = np.array([_days(x["d"]) for x in rows], np.int64); gone = np.array([bool(x["is_retracted"]) for x in rows]) & bool(study["exclude_retracted"]); bare = np.array([not x["cap"] for x in rows]) & bool(study.get("require_caption")); gone |= bare; log.info("retrieve: %d panels left out because their figure has no caption", int(bare.sum())); within, design = r["include_within_article"], r["restrict_to_design"]
    span = int((study["lookback_months"] + 2) * 30.4375) if design else 10 ** 9; start = _days(study["index_start"] + "-01") if design else 0
    def excl(q, t, art, day, gone):
        bad = (q == t) if within else (art[q] == art[t]); gap = day[q] - day[t]; return bad | ((day[q] > 0) & (day[t] > 0) & ((gap < 0) | (gap > span))) | ((gap == 0) & (q < t)) | gone[q] | gone[t]
    yr = np.array([x["yr"] or 0 for x in rows], np.int64); ysort = np.sort(yr)
    asks = ~gone & ((day == 0) | (day >= start)); N = len(rows)
    # exact and hash channels: as mfcir.retrieve
    faiss.omp_set_num_threads(cfg['workers'])
    if not upto:
        groups = defaultdict(list)
        for i, x in enumerate(rows): groups[x["pixhash"]].append(i)
        ex = [(max(i, j, key=lambda z: (day[z], z)), min(i, j, key=lambda z: (day[z], z))) for g in groups.values() if len(g) > 1 for i, j in ([(g[i], g[j]) for i in range(len(g)) for j in range(i + 1, len(g))] if len(g) <= 8 else [(g[0], j) for j in g[1:]])]
        ex = np.array(ex, np.int64).reshape(-1, 2); ex = ex[~excl(ex[:, 0], ex[:, 1], art, day, gone)] if len(ex) else ex
        hq = np.flatnonzero(asks & np.array([(x["n_kp"] or 0) < r["hash_below_keypoints"] for x in rows])); bi = faiss.IndexBinaryFlat(128); bi.add(np.ascontiguousarray(np.frombuffer(b"".join(x["codes"][:16] for x in rows), np.uint8).reshape(-1, 16))); kk, hs = min(32, N), []
        for s in range(0, len(hq), 2000):
            b = hq[s:s + 2000]; D, I = bi.search(np.ascontiguousarray(np.frombuffer(b"".join(rows[i]["codes"] for i in b), np.uint8).reshape(-1, 16)), kk); q = np.repeat(b, 8 * kk); D, I = D.ravel(), I.ravel().astype(np.int64)
            ok = (D <= r["hash_radius"]) & (I >= 0); q, t, d = q[ok], I[ok], D[ok]; ok = ~excl(q, t, art, day, gone); hs.append(top_per_query(q[ok], t[ok], -d[ok].astype(int), np.zeros(ok.sum(), int), r["hash_top_n"])[:3])
        H = tuple(np.concatenate([h[i] for h in hs]) if hs else np.zeros(0, np.int64) for i in range(3)); clock["exact+hash"] = time.time() - t0; t1 = time.time()
    t1 = time.time()
    # local channel
    fdir, files, variants = Path(cfg["data_dir"]) / "features", sorted({x["featfile"] for x in rows}), r["variants"]; size, lo, hi, needs = defaultdict(int), {}, {}, set(); pos = np.full(int(pid.max()) + 1, -1, np.int64); pos[pid] = np.arange(N)
    for i, x in enumerate(rows):
        f = x["featfile"]; size[f] += x["n_kp"]; lo[f], hi[f] = min(lo.get(f, 1 << 40), int(day[i])), max(hi.get(f, 0), int(day[i]) or 1 << 40)
        if asks[i]: needs.add(f)
    total = sum(size.values()); rng = np.random.default_rng(cfg["seed"]); nl = min(65536, max(64, total // r["cell_size"]))
    cf = Path(cfg["data_dir"]) / "retrieval_gpu" / "cells.npy"; cf.parent.mkdir(exist_ok=True)
    if total > r["exact_below"] and cf.exists() and len(np.load(cf, mmap_mode="r")) == min(65536, nl): cells, np_ = Cells(torch.from_numpy(np.load(cf)).to(cu).float()), r["nprobe"]
    elif total > r["exact_below"]:
        smp = []
        for f in files:
            with np.load(fdir / f) as z: d = z["desc"]
            smp.append(d[rng.random(len(d)) < 64 * nl / total])
        smp = torch.from_numpy(np.concatenate(smp)).to(cu); cells = Cells(kmeans(smp, min(nl, len(smp) // 39 + 1), 8, cfg["seed"] % 2 ** 31)); np_ = r["nprobe"]; del smp
    else: cells, np_ = Cells(torch.zeros((1, 128), device=cu)), 1
    np_ = min(np_, cells.n); clock["cells"] = time.time() - t1; (Path(cfg["data_dir"]) / "retrieval_gpu").mkdir(exist_ok=True); np.save(Path(cfg["data_dir"]) / "retrieval_gpu" / "cells.npy", cells.raw.cpu().numpy())
    A, Dy, Go, As = (torch.from_numpy(x).to(cu) for x in (art, day, gone, asks)); shards = group(files, size, r["shard_descriptors"]); cache = OrderedDict()
    def load(fs):
        z = read_files(fdir, fs); own = np.repeat(np.where(z["pid"] < len(pos), pos[np.minimum(z["pid"], len(pos) - 1)], -1), z["n"]); k = own >= 0; own = own[k]; z = dict(desc=z["desc"][k], ang=z["ang"][k], lsz=z["lsz"][k]) if not k.all() else z; return (torch.from_numpy(z["desc"]).to(cu), torch.from_numpy(z["ang"].astype(np.int64)).to(cu), torch.from_numpy(z["lsz"].astype(np.int64)).to(cu), torch.from_numpy(own).to(cu))
    def shard(n):
        if n in cache: cache.move_to_end(n); return cache[n]
        while cache and torch.cuda.mem_get_info()[0] + torch.cuda.memory_reserved() - torch.cuda.memory_allocated() < cfg.get("gpu_spare", 4e9): cache.popitem(last=False); torch.cuda.empty_cache()
        t = time.time(); d, a, l, o = load(shards[n]); c = cells.find(d, 1)[:, 0]; pm, off, cnt = lists(c, cells.n); pz = pm.clamp(min=0); cache[n] = ((interleave(d, pm), off, cnt), a[pz].to(torch.uint8), l[pz].to(torch.int8), o[pz].int(), len(d)); clock["shards"] += time.time() - t; return cache[n]
    vote = lambda D, I, a, l, o, sh, v, K: cast_votes(D, I, a, l, o, sh, v, r, N, lambda q, t: excl(q, t, A, Dy, Go))
    work = Path(cfg["data_dir"]) / "retrieval_gpu" / "answers"; work.mkdir(parents=True, exist_ok=True); qf = [f for f in files if f in needs]; perm = {v: torch.from_numpy(features.PERM[v].astype(np.int64)).to(cu) for v in variants}; nq = 0; parts = []; fy = {}
    for i, x in enumerate(rows): fy[x["featfile"]] = max(fy.get(x["featfile"], 0), int(yr[i]))
    qg = [L[i:i + 8] for y in sorted({fy[f] for f in qf}) for L in ([f for f in qf if fy[f] == y],) for i in range(0, len(L), 8)]; ch = hashlib.sha256(cells.raw.cpu().numpy().tobytes()).hexdigest()
    names = [work / (hashlib.sha256(json.dumps([g, [size[f] for f in g], int(np.searchsorted(ysort, max(fy[f] for f in g), "right")), study, r, fingerprint(cfg), ch]).encode()).hexdigest()[:20] + ".npz") for g in qg]      # changes when any panel up to that year does
    # as many shards as fit stay on the GPU; when the look-back window needs more, the index is searched in passes instead of being reloaded over and over
    torch.cuda.empty_cache()
    per = cfg.get("shards_per_pass") or int(os.environ.get("SHARDS", 0)) or max(1, int((torch.cuda.mem_get_info()[0] - 7.5e9) / (max(sum(size[f] for f in g) for g in shards) * 165))); span_ = [(min(lo[x] for x in g), max(hi[x] for x in g)) for g in shards]
    def wanted(g): glo, ghi = min(lo[x] for x in g), max(hi[x] for x in g); return [n for n, (sl, sh_) in enumerate(span_) if (sl <= ghi or sl == 0) and (sh_ >= glo - span or glo == 0)]
    need = [wanted(g) for g in qg]; plan = [(0, None)] if max(map(len, need), default=0) <= per else [(k, set(range(k, k + per))) for k in range(0, len(shards), per)]; log.info("search: %d shards, %d fit at once, widest window %d, %d pass(es)", len(shards), per, max(map(len, need), default=0), len(plan))
    last = {gi: max(k for k, (_, z) in enumerate(plan) if z is None or z & set(need[gi])) for gi in range(len(qg)) if need[gi]}; hold = {}
    for k_, (start_, inpass) in enumerate(plan):
        cache.clear(); torch.cuda.empty_cache()
        for gi, g in enumerate(tqdm(qg, desc=f"local {start_}", unit="block", mininterval=5)):
            todo = [n for n in need[gi] if inpass is None or n in inpass]
            if not todo or names[gi].exists(): continue
            d, a, l, o = load(g); k = As[o]; d, a, l, o = d[k], a[k], l[k], o[k]; nq += len(d); acc = hold.pop(gi, []); t = time.time(); V = [d[:, perm[v]].contiguous() for v in variants]; pr = [cells.find(x, np_) for x in V]; clock["assign"] += time.time() - t
            for n in todo:
                sh = shard(n); K = min(r["k"], sh[4])
                for vi, v in enumerate(variants):
                    t = time.time(); D, I = scan(sh[0], V[vi], pr[vi], K); clock["scan"] += time.time() - t; t = time.time(); z = vote(D, I, a, l, o, sh, v, K); clock["vote"] += time.time() - t
                    if z: acc.append((*(x.cpu().numpy() for x in z), np.full(len(z[0]), vi)))
            p = top_per_query(*(np.concatenate(x) for x in zip(*acc)), r["top_n"]) if acc else tuple(np.zeros(0, np.int64) for _ in range(4))
            if k_ < last[gi]: hold[gi] = [p]; continue
            gi % 10 or log.info("search: block %d of %d, %.0f s, %s", gi, len(qg), time.time() - t0, {k: round(v, 1) for k, v in clock.items()}); t_ = names[gi].with_suffix(".tmp.npz"); np.savez(t_, q=pid[p[0]], t=pid[p[1]], v=p[2], w=p[3]); t_.rename(names[gi])
    if upto: log.info("search through %d: %d blocks ready, %.0f s, %s", upto, len(qg), time.time() - t0, {k: round(v, 1) for k, v in clock.items()}); return
    for f in (names[gi] for gi in last):
        with np.load(f) as z: parts.append((pos[z["q"]], pos[z["t"]], z["v"], z["w"]))
    Lc = top_per_query(*(np.concatenate(x) for x in zip(*parts)), r["top_n"]) if parts else tuple(np.zeros(0, np.int64) for _ in range(4))
    # one row per pair: candidates.npz (hamming, votes, variant = -1 when that channel did not find it)
    Q, T_ = (np.concatenate([x.astype(np.int64) for x in z]) for z in ((ex[:, 0], H[0], Lc[0]), (ex[:, 1], H[1], Lc[1]))); ka, kb = np.minimum(pid[Q], pid[T_]), np.maximum(pid[Q], pid[T_]); u, inv = np.unique(ka << 32 | kb, return_inverse=True); n1, n2 = len(ex), len(ex) + len(H[0])
    out = dict(a=u >> 32, b=u & 0xffffffff, exact=np.zeros(len(u), np.int8), hamming=np.full(len(u), -1, np.int16), votes=np.full(len(u), -1, np.int32), variant=np.full(len(u), -1, np.int8)); out["exact"][inv[:n1]] = 1; out["hamming"][inv[n1:n2]] = -H[2]; out["votes"][inv[n2:]] = Lc[2]; out["variant"][inv[n2:]] = Lc[3]
    lone = (out["variant"] < 0) & (out["hamming"] < 0); out["hamming"][lone] = 999      # exact matches no other channel found: straight to the original code
    dst = work.parent / "candidates.npz"; np.savez(dst.with_suffix(".tmp.npz"), **out); dst.with_suffix(".tmp.npz").rename(dst); clock["total_local"] = time.time() - t1
    st = dict(panels=N, index_panels=int(asks.sum()), exact=len(ex), hash=len(H[0]), local=len(Lc[0]), candidates=len(u), descriptors=total, queries=nq * len(variants), reused=len(last) - sum(1 for _ in ()) if nq == 0 else None, shards=len(shards), seconds=round(time.time() - t0, 1), clock={k: round(v, 2) for k, v in clock.items()}, config=fingerprint(cfg)); log.info("retrieve_gpu: %s", st); db.set_meta(con, "retrieve_stats", st); return st


def cast_votes(dist, idx, qa, ql, qo, sh, v, r, N, exclude):
    d = torch.sqrt(dist.double()).float() / features.SCALE; d[idx < 0] = 1e18; kth = d.max(1, keepdim=True)[0]; good = (idx >= 0) & ((d < r["ratio"] * kth) | (d < r["abs_dist"])); qi, col = torch.nonzero(good, as_tuple=True)
    if not len(qi): return None
    ti, dd = idx[qi, col], dist[qi, col]; t, q = sh[3][ti].long(), qo[qi]; ok = ~exclude(q, t); qi, ti, t, q, dd = qi[ok], ti[ok], t[ok], q[ok], dd[ok]
    if not len(qi): return None
    o = torch.argsort(dd, stable=True); key = qi[o] * N + t[o]; o2 = torch.argsort(key, stable=True); key = key[o2]; f = torch.ones_like(key, dtype=torch.bool); f[1:] = key[1:] != key[:-1]; s = o[o2][f]; qi, ti, t, q = qi[s], ti[s], t[s], q[s]
    an = features_angle(qa[qi].double() / 256 * 2 * np.pi, v); an = torch.floor(an / (2 * np.pi) * 256).long(); da = torch.remainder(sh[1][ti].long() - an, 256) // 16; ds = torch.clamp(torch.div(sh[2][ti].long() - ql[qi] + 64, 4, rounding_mode="floor"), 0, 31)
    pair = q * N + t; k = torch.cat([pair * 1024 + ((da + a) % 16) * 64 + ds + b for a in (0, 1) for b in (0, 1)]); u, c = torch.unique(k, return_counts=True); m = c >= r["min_votes"]; u, c = u[m], c[m]
    if not len(u): return None
    pr, inv = torch.unique(u // 1024, return_inverse=True); vo = torch.zeros(len(pr), dtype=torch.int64, device=cu).scatter_reduce_(0, inv, c, "amax"); return pr // N, pr % N, vo


class Index:
    """mfcir.retrieve.LocalIndex on the GPU, for mfcir.validate."""
    def __init__(self, desc, ang, lsz, owner, cfg, cells):
        self.r, self.cells = cfg["retrieval"], cells or Cells(torch.zeros((1, 128), device=cu)); d = torch.from_numpy(desc).to(cu); pm, off, cnt = lists(self.cells.find(d, 1)[:, 0], self.cells.n); z = pm.clamp(min=0); t = lambda x, k: torch.from_numpy(np.ascontiguousarray(x)).to(cu)[z].to(k)
        self.sh = ((interleave(d, pm), off, cnt), t(ang.astype(np.int64), torch.uint8), t(lsz.astype(np.int64), torch.int8), t(owner, torch.int32), len(desc))
    def query(self, desc, ang, lsz, qrow, exclude, variants, r, cells=None):
        q = [torch.from_numpy(np.asarray(x, np.int64)).to(cu) for x in (ang, lsz, qrow)]; d = torch.from_numpy(desc).to(cu); K = min(r["k"], self.sh[4]); out = []
        for i, v in enumerate(variants):
            x = d[:, torch.from_numpy(features.PERM[v].astype(np.int64)).to(cu)].contiguous(); D, I = scan(self.sh[0], x, self.cells.find(x, min(r["nprobe"], self.cells.n)), K); z = cast_votes(D, I, *q, self.sh, v, r, 1 << 26, lambda a, t: t < 0)
            if z: out.append((*(y.cpu().numpy() for y in z), np.full(len(z[0]), i)))
        return tuple(np.concatenate(x) for x in zip(*out)) if out else tuple(np.zeros(0, np.int64) for _ in range(4))


def features_angle(a, name):
    if "mirror" in name: a = np.pi - a
    if "invert" in name: a = a + np.pi
    return torch.remainder(a, 2 * np.pi)


if __name__ == "__main__":      # retrieve_gpu.py DIR YEAR : search ahead through a finished year
    import sys
    from mfcir import config
    c = config.load(data_dir=sys.argv[1]); c["workers"] = 2; run(c, int(sys.argv[2]))
