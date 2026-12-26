"""Search cost at full-corpus geometry: 65,536 cells, 8M-descriptor shards, 8,000-panel query blocks. Descriptors: real ones, jittered."""
import common, sys, time, glob, numpy as np, torch
import retrieve_gpu as R
cu = "cuda"; X = torch.from_numpy(np.concatenate([np.load(f)["desc"] for f in sorted(glob.glob(sys.argv[1] + "/features/f_*.npz"))])).to(cu); g = torch.Generator(cu).manual_seed(1)
def jit(n):
    o = []
    for s in range(0, n, 1 << 21): m = min(1 << 21, n - s); o.append((X[torch.randint(len(X), (m,), generator=g, device=cu)].short() + (torch.randn((m, 128), generator=g, device=cu) * 14).short()).clamp(0, 255).byte())
    return torch.cat(o)
def T(f): torch.cuda.synchronize(); t = time.time(); r = f(); torch.cuda.synchronize(); return r, time.time() - t
smp = jit(1_500_000 if len(sys.argv) < 3 else int(sys.argv[2])); c, t = T(lambda: R.kmeans(smp, 65536, 1, 1)); print(f"k-means: {t:.1f} s per pass, 8 passes = {8*t:.0f} s once", flush=True)
C = R.Cells(c); q = jit(1_000_000); (p, t) = T(lambda: C.find(q, 12)); print(f"cell assignment: {len(q)/t/1e6:.2f} M descriptors/s", flush=True); ta = t / len(q)
ex = R.nearest(q[:20000], C.raw.float(), 12, 2048); 
for pb in (16, 24, 32): C.probe = pb; (z, tz) = T(lambda: C.find(q, 12)); print(pb, "groups: %.2f M/s, top-12 agreement %.2f%%" % (len(q) / tz / 1e6, 100 * np.mean([len(set(a) & set(b)) / 12 for a, b in zip(ex.tolist(), z[:20000].tolist())])), flush=True)
C.probe = 48; print("agreement with exact cells: top-1 %.2f%%, top-12 %.2f%%" % (100 * (ex[:, 0] == p[:20000, 0]).float().mean(), 100 * np.mean([len(set(a) & set(b)) / 12 for a, b in zip(ex.tolist(), p[:20000].tolist())])))
import faiss; faiss.omp_set_num_threads(8); h = faiss.IndexHNSWFlat(128, 32); h.hnsw.efConstruction, h.hnsw.efSearch = 80, 64; h.add(C.raw.float().cpu().numpy()); I = h.search(q[:20000].float().cpu().numpy(), 12)[1]; print("original's HNSW: top-1 %.2f%%, top-12 %.2f%%" % (100 * np.mean(I[:, 0] == ex[:, 0].cpu().numpy()), 100 * np.mean([len(set(a) & set(b)) / 12 for a, b in zip(ex.tolist(), I.tolist())])), flush=True)
d = jit(8_000_000); (o, t1) = T(lambda: C.find(d, 1)[:, 0]); (z, t0) = T(lambda: R.lists(o, C.n)); ix = (R.interleave(d, z[0]), z[1], z[2]); (r, t2) = T(lambda: R.scan(ix, q, p, 24)); print(f"shard build {t1:.1f} s; scan {len(q)/t2/1e6:.2f} M queries/s per shard", flush=True)
panels, idx = 396551 * 4.48, 335260 * 4.48; Q = idx * 159 * 4; sh = panels * 159 / 8e6; win = .40 * sh; tot = dict(assign=Q * ta, scan=Q * win * t2 / len(q), shards=sh * t1); print("FULL CORPUS on this card, minutes:", {k: round(v / 60, 1) for k, v in tot.items()}, "shards", round(sh), "in window", round(win, 1), "peak GB", round(torch.cuda.max_memory_allocated() / 1e9, 1))
