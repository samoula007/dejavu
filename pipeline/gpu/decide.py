"""Decisions of mfcir's own comparison code on the pairs near the bar.
decide.py work DIR PART PARTS   take every PARTS-th block of near/*.npz, starting at PART; waits for more until near/COMPLETE; finished blocks are kept in decided/
decide.py merge DIR             put all decisions into the database and the final counts into meta"""
import common, sys, os, json, time, pickle, sqlite3, multiprocessing as mp
from pathlib import Path
import numpy as np
from mfcir import config, db, verify
from mfcir.config import fingerprint
import verify_gpu as V
CH = 256
def blocks(D):
    for f in sorted((D / "near").glob("g????.npz")):
        n = len(np.load(f)["a"])
        for s in range(0, n, CH): yield f, s
def main():
    cmd, D = sys.argv[1], Path(sys.argv[2]); cfg = config.load(data_dir=str(D)); W = int(os.environ.get("WORKERS", 8)); out = D / "decided"; out.mkdir(exist_ok=True); name = lambda f, s: out / f"{f.stem}_{s:08d}.pkl"
    if cmd == "work":
        k, K = int(sys.argv[3]), int(sys.argv[4]); con = sqlite3.connect(f"file:{D}/mfcir.sqlite?mode=ro", uri=True, timeout=120); seen, t0, n = set(), time.time(), 0
        with mp.get_context("spawn").Pool(W, V._init, (cfg,)) as pool:
            while True:
                last = (D / "near" / "COMPLETE").exists(); L = [(f, s) for i, (f, s) in enumerate(blocks(D)) if (s // CH + int(f.stem[1:])) % K == k and (f, s) not in seen and not name(f, s).exists()]; L = L[::-1] if os.environ.get("BACK") else L; run = []
                for f, s in L:
                    if name(f, s).exists(): seen.add((f, s)); continue      # another machine was faster
                    z = np.load(f); a, b, h, v = (z[x][s:s + CH] for x in ("a", "b", "hamming", "variant")); ids = sorted({int(x) for x in (*a, *b)}); info = {r[0]: (r[1], tuple(r[2:])) for q in range(0, len(ids), 500) for r in con.execute(f"SELECT p.panel_id,f.path,p.x,p.y,p.w,p.h FROM panels p JOIN figures f USING(figure_id) WHERE p.panel_id IN({','.join('?' * len(ids[q:q + 500]))})", ids[q:q + 500])}
                    J = [(int(x), int(y), *info[int(x)], *info[int(y)], V.NAMES[c] if c >= 0 else None, int(m) if m >= 0 else None) for x, y, m, c in zip(a, b, h, v)]; seen.add((f, s)); run.append((f, s, [pool.apply_async(V._decide, (J[q:q + 8],)) for q in range(0, len(J), 8)]))
                    while len(run) > max(3, W // 4): n += save(run.pop(0), name)
                while run: n += save(run.pop(0), name)
                if L: print(time.strftime("%T"), "decided", n, f"{n / (time.time() - t0):.0f}/s", flush=True)
                if last and not L: break
                time.sleep(3)
        print("PART DONE", k, K, n); return
    con = db.connect(cfg); fp = fingerprint(cfg); T = dict(json.loads((D / "near" / "COMPLETE").read_text()), strong=0, review=0, layout=0, errors=0, opened=0); miss = [n for n in (name(f, s) for f, s in blocks(D)) if not n.exists()]
    if miss: raise SystemExit(f"{len(miss)} blocks are not decided yet")
    with con: con.execute("DELETE FROM matches"); con.execute("DELETE FROM candidates")
    for f, s in blocks(D):
        z = np.load(f); R = pickle.load(open(name(f, s), "rb")); at = {(int(x), int(y)): i for i, (x, y) in enumerate(zip(z["a"], z["b"]))}; T["opened"] += len(R)
        for r in R: k = "errors" if r[2] is None else r[2]["tier"]; T[k] = T.get(k, 0) + 1
        with con:
            con.executemany("INSERT OR REPLACE INTO candidates(a,b,exact,hamming,votes,variant,status) VALUES(?,?,?,?,?,?,?)", [(x, y, int(z["exact"][i]), int(z["hamming"][i]) if z["hamming"][i] >= 0 else None, int(z["votes"][i]) if z["votes"][i] >= 0 else None, V.NAMES[z["variant"][i]] if z["variant"][i] >= 0 else None, "done" if r else "error") for x, y, r, _ in R for i in (at[(x, y)],)])
            con.executemany(f"INSERT OR REPLACE INTO matches(a,b,config,{','.join(verify.COLS)}) VALUES({','.join('?' * (len(verify.COLS) + 3))})", [(x, y, fp, *[json.dumps(r[c]) if c == "matrix" and c in r else r.get(c) for c in verify.COLS]) for x, y, r, _ in R if r])
    T["reject"] = T["pairs"] - T["strong"] - T["review"] - T["layout"] - T["errors"]; db.set_meta(con, "verify_stats", T); print("MERGED", json.dumps(T))
def save(x, name):
    f, s, rs = x; R = [r for q in rs for r in q.get()]; p = name(f, s); t = p.with_suffix(".tmp"); t.write_bytes(pickle.dumps(R)); t.rename(p); return len(R)
if __name__ == "__main__": main()
