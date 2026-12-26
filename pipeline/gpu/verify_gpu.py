"""Stage 3. The GPU matches saved descriptors and discards pairs that cannot pass; RANSAC is mfcir.verify.match on those matches; whatever comes near the bar is
decided by mfcir.verify.compare on the images with OpenCV's own features. So the GPU can only discard, never decide. Rejected pairs are counted, not stored."""
import common, json, os, time, multiprocessing as mp
import packs; packs.use()
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2, numpy as np
from mfcir import db, features, verify
from mfcir.config import fingerprint, logger
MARGIN = 2                       # pairs within this many matched points of the bar still go to the original code
NAMES = list(features.PERM); _real = verify.ratio_match; _pre = [None]; _z = np.zeros((4, 128), np.uint8)
def _ratio(q, t, ratio): return _pre[0] if _pre[0] is not None else _real(q, t, ratio)
_extract = features.extract


def _cached(g, n, balance=0, block=0, limit=0.45):
    """OpenCV features of an image, computed once and kept on disk under the hash of its pixels: a template can be in hundreds of pairs."""
    import hashlib
    h = hashlib.sha1(repr((g.shape, n, balance, block, limit)).encode(), usedforsecurity=False); h.update(np.ascontiguousarray(g)); h = h.hexdigest(); p = Path(os.environ["FCACHE"]) / h[:2] / (h + ".npy")
    if p.exists(): z = np.load(p); return z[:, :16].copy().view(np.float32).reshape(-1, 4), z[:, 16:].copy()
    k, d = _extract(g, n, balance, block, limit); assert k.dtype == np.float32 and d.dtype == np.uint8 and k.shape[1] == 4; p.parent.mkdir(parents=True, exist_ok=True); t = p.with_name(f"{h}.{os.getpid()}.tmp.npy"); np.save(t, np.hstack([np.ascontiguousarray(k).view(np.uint8).reshape(len(k), 16), d])); t.rename(p); return k, d


def _init(cfg):
    verify._init(cfg); verify.ratio_match = _ratio
    if not os.environ.get("FCACHE") and os.path.isdir("/root/w/fcache"): os.environ["FCACHE"] = "/root/w/fcache"
    if os.environ.get("FCACHE"): features.extract = _cached


def _ransac(job):
    """Which of these pairs come near the bar. pts: matched points (xa, ya, xb, yb), pair i owning rows e[i]:e[i+1]."""
    var, wb, e, pts = job; v = dict(verify._CFG["verify"]); v["min_inliers"] -= MARGIN; out = []
    for i in range(len(var)):
        p = pts[e[i]:e[i + 1]]; k = np.arange(len(p)); _pre[0] = (k, k); m = verify.match(p[:, :2], _z, p[:, 2:], _z, int(wb[i]), NAMES[var[i]], v)
        if m and m["n"] >= v["min_inliers"]: out.append(i)
    _pre[0] = None; return out


def _decide(jobs):
    out = []; _pre[0] = None
    for a, b, pa, ba, pb, bb, hint, ham in jobs:
        try: out.append((a, b, verify.compare(verify._load(pa, ba), verify._load(pb, bb), verify._CFG, hint, ham), None))
        except Exception as e: out.append((a, b, None, f"{type(e).__name__}: {e}"[:200]))
    return out


def run(cfg, hold=None, near_only=False):
    """near_only: write the pairs that come near the bar to near/ and leave the decisions to decide.py, which can run on several machines."""
    import torch
    from glib import L as lib
    from retrieve_gpu import interleave
    cu = "cuda"; P = lambda t: t.data_ptr(); con, log, t0 = db.connect(cfg), logger(cfg, "verify"), time.time(); v, fp, D = cfg["verify"], fingerprint(cfg), Path(cfg["data_dir"]); fdir = D / "features"; clock = defaultdict(float)
    with np.load(D / "retrieval_gpu" / "candidates.npz") as z: C = {k: z[k] for k in z.files}
    files = sorted(r[0][2:8] for r in con.execute("SELECT DISTINCT featfile FROM panels WHERE featfile IS NOT NULL")); N = [np.load(fdir / f"w_{f}.n.npy") for f in files]; top = int(max(n[0].max() for n in N)) + 1; nn, first, fno, wbs = (np.zeros(top, np.int64) for _ in range(4))
    for k, (i, n) in enumerate(N): nn[i], first[i], fno[i] = n, np.cumsum(n) - n, k
    for p, w, h in con.execute("SELECT panel_id,w,h FROM panels WHERE kind='photo'"): wbs[p] = common.fitted(w, h, cfg["work_side"], 300)[0]
    a, b, var, ham = C["a"], C["b"], C["variant"].astype(np.int64), C["hamming"]; hold = hold or cfg.get("hold_files") or max(1, int((torch.cuda.mem_get_info()[0] - 5e9) / 3.8e8)); ga = fno[a] // hold; order = np.lexsort((fno[b], ga)); sig = f"{fp}:{len(a)}:{hold}:{int(a.sum()) ^ int(b.sum())}"
    done = db.get_meta(con, "verify_done") or {}; done = done if done.get("sig") == sig else dict(sig=sig, groups=[], st=dict(pairs=0, gated=0, ransac=0, opened=0, strong=0, review=0, layout=0, reject=0, errors=0)); st = dict(done["st"]); late = deque()
    if not done["groups"]: con.execute("DELETE FROM matches"); con.execute("DELETE FROM candidates"); con.commit()
    PD = np.dtype([("a", "i8"), ("b", "i8"), ("na", "i4"), ("nb", "i4"), ("var", "i4"), ("out", "i4")]); perm = torch.from_numpy(np.stack([features.PERM[n] for n in NAMES]).astype(np.uint8)).to(cu); need = v["min_inliers"] - MARGIN; log.info("verify_gpu: %d pairs, %d groups of %d files", len(a), len(set(ga.tolist())), hold)
    norm = lambda x: torch.cat([1 / torch.sqrt((c.float() ** 2).sum(1)).clamp(min=1e-6) for c in x.split(1 << 22)]) if len(x) else torch.empty(0, device=cu)
    rd = lambda k: (np.load(fdir / f"w_{files[k]}.desc.npy"), np.load(fdir / f"w_{files[k]}.kp.npy")[:, :2]); pool = mp.get_context("spawn").Pool(cfg["workers"], _init, (cfg,)); Rq, near = deque(), []
    def drain(limit):
        while Rq and (len(Rq) > limit or Rq[0][1].ready()): ix, r = Rq.popleft(); near.extend(ix[r.get()].tolist())
    def settle(keep):
        while len(late) > keep:
            t = time.time(); g, nj, at_, seen, rs = late.popleft(); res = [r for x in rs for r in x.get()]; T = done["st"]; T["opened"] += nj; done["groups"].append(g); T.update({k: seen[k] for k in ("pairs", "gated", "ransac")})
            for r in res: T["errors" if r[2] is None else r[2]["tier"]] += 1; r[3] and log.warning("pair %s-%s: %s", r[0], r[1], r[3])
            with con:
                con.executemany("INSERT OR REPLACE INTO candidates(a,b,exact,hamming,votes,variant,status) VALUES(?,?,?,?,?,?,?)", [(x, y, int(C["exact"][i]), int(ham[i]) if ham[i] >= 0 else None, int(C["votes"][i]) if C["votes"][i] >= 0 else None, NAMES[var[i]] if var[i] >= 0 else None, "done" if r else "error") for x, y, r, _ in res for i in (at_[(x, y)],)])
                con.executemany(f"INSERT OR REPLACE INTO matches(a,b,config,{','.join(verify.COLS)}) VALUES({','.join('?' * (len(verify.COLS) + 3))})", [(x, y, fp, *[json.dumps(r[c]) if c == "matrix" and c in r else r.get(c) for c in verify.COLS]) for x, y, r, _ in res if r])
                con.execute("INSERT OR REPLACE INTO meta VALUES('verify_done',?)", (json.dumps(done),))
            clock["settle"] += time.time() - t; log.info("verify_gpu: group %d done, %s", g, T)
    with ThreadPoolExecutor(8) as io:
        for g in np.unique(ga).tolist():
            if g in done["groups"]: continue
            t = time.time(); G = order[np.searchsorted(ga[order], g):np.searchsorted(ga[order], g, "right")]; st["pairs"] += len(G); near.clear(); near.extend(G[ham[G] >= 0].tolist()); G = G[ham[G] < 0]
            if not len(G):      # only pairs of the hash and exact channels here: all of them go to the original code
                assert near_only; nx = np.array(sorted(near, key=lambda i: (a[i], b[i])), np.int64); (D / "near").mkdir(exist_ok=True); tp = D / "near" / f"g{g:04d}.tmp.npz"; np.savez(tp, a=a[nx], b=b[nx], hamming=ham[nx], variant=var[nx], votes=C["votes"][nx], exact=C["exact"][nx]); tp.rename(D / "near" / f"g{g:04d}.npz")
                done["groups"].append(g); done["st"] = dict(st); con.execute("INSERT OR REPLACE INTO meta VALUES('verify_done',?)", (json.dumps(done),)); con.commit(); continue
            ua = np.unique(a[G]); fa = np.unique(fno[ua]); parts = list(io.map(rd, fa.tolist())); base = np.zeros(len(files), np.int64); base[fa] = np.cumsum([0] + [len(x[0]) for x in parts])[:-1]; X = torch.cat([torch.from_numpy(x[0]).to(cu) for x in parts]); KA = torch.cat([torch.from_numpy(x[1]).to(cu) for x in parts]); del parts
            na_ = torch.from_numpy(nn[ua]).to(cu); s_ = torch.from_numpy(base[fno[ua]] + first[ua]).to(cu); pad = (na_ + 31) // 32 * 32; o_ = torch.cumsum(pad, 0) - pad; at = np.zeros(top, np.int64); at[ua] = o_.cpu().numpy(); w_ = torch.repeat_interleave(torch.arange(len(ua), device=cu), pad); k_ = torch.arange(int(pad.sum()), device=cu) - o_[w_]; rows = torch.where(k_ < na_[w_], s_[w_] + k_, -1)
            ia = norm(X)[rows.clamp(min=0)]; KA = KA[rows.clamp(min=0)]; XA = interleave(X, rows); del X, w_, k_, rows; torch.cuda.synchronize(); clock["load_a"] += time.time() - t; fb = np.unique(fno[b[G]]).tolist(); BF = cfg.get("b_files", 5); fb = [fb[i:i + BF] for i in range(0, len(fb), BF)]; fut = deque((k, [io.submit(rd, z) for z in k]) for k in fb[:3]); nxt = 3; s = 0; FB = fno[b[G]]      # several files of later panels per step
            while fut:
                t = time.time(); k, f = fut.popleft(); f = [x.result() for x in f]; clock["read_wait"] += time.time() - t; t = time.time()
                if nxt < len(fb): fut.append((fb[nxt], [io.submit(rd, z) for z in fb[nxt]])); nxt += 1
                XB, KB = (torch.cat([torch.from_numpy(x[j]).to(cu) for x in f]) for j in (0, 1)); iv = norm(XB); bb = np.zeros(len(files), np.int64); bb[k] = np.cumsum([0] + [len(x[0]) for x in f])[:-1]; del f; e = np.searchsorted(FB, k[-1], "right"); clock["load_b"] += time.time() - t
                for s1 in range(s, e, 30000):
                    t = time.time(); c = G[s1:min(e, s1 + 30000)]; ca, cb = a[c], b[c]; pr = np.zeros(len(c), PD); pr["a"], pr["b"], pr["na"], pr["nb"], pr["var"] = at[ca], first[cb] + bb[fno[cb]], nn[ca], nn[cb], var[c]; pr["out"] = np.cumsum(pr["nb"]) - pr["nb"]; n = int(pr["nb"].sum())
                    prt = torch.from_numpy(pr.view(np.uint8).reshape(-1)).to(cu); nb = torch.from_numpy(nn[cb]).to(cu); r2p = torch.repeat_interleave(torch.arange(len(c), device=cu), nb).int(); ans = torch.empty(n, dtype=torch.int32, device=cu); assert lib.g_match(P(XA), P(ia), P(XB), P(iv), P(prt), P(r2p), P(perm), n, float(v["ratio"]) ** 2, P(ans)) == 0
                    w = torch.nonzero(ans >= 0)[:, 0]; pk = r2p[w].long(); A_ = torch.from_numpy(at[ca]).to(cu)[pk] + ans[w]; B_ = w + torch.from_numpy(pr["b"] - pr["out"]).to(cu)[pk]
                    ud = torch.unique(pk * (1 << 32) + A_); keep = (torch.bincount(pk, minlength=len(c)) >= need) & (torch.bincount(ud >> 32, minlength=len(c)) >= need); m = keep[pk]; pts = torch.cat([KA[A_[m]], KB[B_[m]]], 1).cpu().numpy(); kk = torch.nonzero(keep)[:, 0].cpu().numpy(); cnt = torch.bincount(pk[m], minlength=len(c)).cpu().numpy()[kk]; e_ = np.concatenate([[0], np.cumsum(cnt)])
                    st["gated"] += len(c) - len(kk); st["ransac"] += len(kk); clock["match"] += time.time() - t; t = time.time()
                    for q in range(0, len(kk), 1000): z = kk[q:q + 1000]; lo, hi = e_[q], e_[min(len(kk), q + 1000)]; Rq.append((c[z], pool.apply_async(_ransac, ((var[c[z]], wbs[cb[z]], e_[q:q + len(z) + 1] - lo, pts[lo:hi]),))))
                    drain(12 * cfg["workers"]); clock["ransac_wait"] += time.time() - t
                s = e
            del XA, KA, ia; t = time.time(); drain(0); clock["ransac_wait"] += time.time() - t; t = time.time(); 
            if near_only:
                (D / "near").mkdir(exist_ok=True); nx = np.array(sorted(near, key=lambda i: (a[i], b[i])), np.int64); tp = D / "near" / f"g{g:04d}.tmp.npz"; np.savez(tp, a=a[nx], b=b[nx], hamming=ham[nx], variant=var[nx], votes=C["votes"][nx], exact=C["exact"][nx]); tp.rename(D / "near" / f"g{g:04d}.npz")
                done["groups"].append(g); done["st"] = dict(st); con.execute("INSERT OR REPLACE INTO meta VALUES('verify_done',?)", (json.dumps(done),)); con.commit(); log.info("verify_gpu: group %d, %d near the bar, %s %s", g, len(nx), st, {k: round(x) for k, x in clock.items()}); continue
            ids = sorted({int(x) for i in near for x in (a[i], b[i])}); info = {}
            for q in range(0, len(ids), 500): S = ids[q:q + 500]; info.update({r[0]: (r[1], tuple(r[2:])) for r in con.execute(f"SELECT p.panel_id,f.path,p.x,p.y,p.w,p.h FROM panels p JOIN figures f USING(figure_id) WHERE p.panel_id IN({','.join('?' * len(S))})", S)})
            near.sort(key=lambda i: (a[i], b[i])); J = [(int(a[i]), int(b[i]), *info[int(a[i])], *info[int(b[i])], NAMES[var[i]] if var[i] >= 0 else None, int(ham[i]) if ham[i] >= 0 else None) for i in near]; late.append((g, len(J), {(int(a[i]), int(b[i])): i for i in near}, dict(st), [pool.apply_async(_decide, (J[q:q + 8],)) for q in range(0, len(J), 8)])); clock["decide"] += time.time() - t; settle(1)
        settle(0)
    if near_only: pool.close(); pool.join(); (D / "near" / "COMPLETE").write_text(json.dumps(done["st"])); log.info("verify_gpu: near list complete, %.0f s", time.time() - t0); return done["st"]
    pool.close(); pool.join(); st = done["st"]; out = dict(st, reject=st["pairs"] - st["strong"] - st["review"] - st["layout"] - st["errors"], seconds=round(time.time() - t0, 1), clock={k: round(x, 2) for k, x in clock.items()}, config=fp); log.info("verify_gpu: %s", out); db.set_meta(con, "verify_stats", out); return out
