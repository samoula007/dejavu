"""Pair checking in rounds while the search is still running. Each round takes the finished search blocks, finds the pairs near the bar and has them decided.
rounds.py run DIR ROUNDS_DIR    until DIR/retrieval_gpu/candidates.npz of the finished search exists (marker file SEARCH_DONE in ROUNDS_DIR), then the last round:
                                every pair of the final list that no round has covered with the same orientation, and all pairs of the exact and hash channels
rounds.py merge DIR ROUNDS_DIR  all decisions into the database; refuses if any pair of the final list is not accounted for"""
import common, sys, os, json, time, glob, pickle, shutil, sqlite3, subprocess, numpy as np
from collections import Counter
from pathlib import Path
from mfcir import config, db, verify
from mfcir.config import fingerprint
D, O = Path(sys.argv[2]), Path(sys.argv[3]); W = os.environ.get("WORKERS", "12"); K = lambda a, b, v: (a.astype(np.int64) << 28 | b.astype(np.int64)) << 2 | v.astype(np.int64)      # panel ids < 2^23


def light():
    p = O / "light.sqlite"
    if p.exists(): return p
    s, d = sqlite3.connect(f"file:{D}/mfcir.sqlite?mode=ro", uri=True, timeout=120), sqlite3.connect(O / "light.tmp")
    for t in ("panels", "figures"): d.execute(next(r[0] for r in s.execute("SELECT sql FROM sqlite_master WHERE name=?", (t,))))
    d.executemany("INSERT INTO panels(panel_id,figure_id,article_id,idx,x,y,w,h,kind,featfile) VALUES(?,?,?,?,?,?,?,?,?,?)", s.execute("SELECT panel_id,figure_id,article_id,idx,x,y,w,h,kind,featfile FROM panels WHERE kind='photo'")); d.executemany("INSERT INTO figures(figure_id,path) VALUES(?,?)", s.execute("SELECT figure_id,path FROM figures")); d.commit(); d.close(); (O / "light.tmp").rename(p); return p


def start(n, c):
    """Candidates c -> round n: matching now, decisions in a process of their own."""
    r = O / f"r{n:02d}"; shutil.rmtree(r, ignore_errors=True); (r / "retrieval_gpu").mkdir(parents=True); os.symlink(D / "features", r / "features"); shutil.copy(light(), r / "mfcir.sqlite"); np.savez(r / "retrieval_gpu/candidates.npz", **c)
    dec = subprocess.Popen([sys.executable, "decide.py", "work", str(r), "0", "1"], cwd=common.HERE, env=dict(os.environ, WORKERS=W), stdout=open(r / "decide.log", "w"), stderr=subprocess.STDOUT); t = time.time(); e = subprocess.run([sys.executable, "near.py", str(r)], cwd=common.HERE, env=dict(os.environ, WORKERS="6"), stdout=open(r / "near.log", "w"), stderr=subprocess.STDOUT).returncode
    if e: dec.kill(); raise SystemExit(f"round {n} failed: {r}/near.log")
    nn = sum(len(np.load(f)["a"]) for f in glob.glob(str(r / "near/g????.npz"))); print(time.strftime("%T"), f"round {n}: {len(c['a'])} pairs matched in {time.time() - t:.0f} s, {nn} near the bar", flush=True); return dec


def run():
    O.mkdir(exist_ok=True); used, n, live, least = set(), len(glob.glob(str(O / "r??"))), [], int(os.environ.get("LEAST", 30))
    for f in glob.glob(str(O / "used_*.json")): used |= set(json.load(open(f)))
    while True:
        end = (O / "SEARCH_DONE").exists(); F = [f for f in sorted(glob.glob(str(D / "retrieval_gpu/answers/*.npz")), key=os.path.getmtime) if "tmp" not in f and f not in used]
        if not end and len(F) >= least:
            Z = [np.load(f) for f in F]; q, t, v, w = (np.concatenate([z[k] for z in Z]) for k in "qtvw"); m = -np.ones(len(q), np.int64); live.append(start(n, dict(a=np.minimum(q, t), b=np.maximum(q, t), exact=m * 0, hamming=m, votes=v, variant=w))); used |= set(F); json.dump(F, open(O / f"used_{n:02d}.json", "w")); n += 1; continue
        if end: break
        time.sleep(4)
    with np.load(D / "retrieval_gpu/candidates.npz") as z: C = {k: z[k] for k in z.files}
    cov = np.unique(np.concatenate([K(z["a"], z["b"], z["variant"]) for f in glob.glob(str(O / "r??/retrieval_gpu/candidates.npz")) for z in (np.load(f),)] or [np.zeros(0, np.int64)])); left = (C["hamming"] >= 0) | (C["exact"] > 0) | ~np.isin(K(C["a"], C["b"], np.maximum(C["variant"], 0)), cov)
    print("final list", len(C["a"]), "pairs; covered by rounds", int((~left).sum()), "; last round", int(left.sum()), flush=True)
    if left.any(): live.append(start(n, {k: x[left] for k, x in C.items()}))
    for p in live:
        if p.wait(): raise SystemExit("a decision process failed: see decide.log")
    for r in sorted(O.glob("r??")):      # rounds whose decisions were left to an earlier process
        gap = lambda: [1 for f in (r / "near").glob("g????.npz") for s in range(0, len(np.load(f)["a"]), 256) if not (r / "decided" / f"{f.stem}_{s:08d}.pkl").exists()]
        while gap():
            if subprocess.run(["pgrep", "-f", f"decide.py work {r} "], stdout=subprocess.DEVNULL).returncode:
                if gap() and subprocess.run([sys.executable, "decide.py", "work", str(r), "0", "1"], cwd=common.HERE, env=dict(os.environ, WORKERS=W), stdout=open(r / "decide.log", "a"), stderr=subprocess.STDOUT).returncode: raise SystemExit("a decision process failed: see decide.log")
            time.sleep(3)
    print("ALL ROUNDS DONE", flush=True)


def merge():
    with np.load(D / "retrieval_gpu/candidates.npz") as z: C = {k: z[k] for k in z.files}
    key = K(C["a"], C["b"], np.maximum(C["variant"], 0)); o = np.argsort(key); ks = key[o]; seen = np.zeros(len(key), bool); T = Counter(pairs=len(key)); cfg = config.load(data_dir=str(D)); con = db.connect(cfg); fp = fingerprint(cfg); common.frozen(cfg); best = {}
    for r in sorted(O.glob("r??")):
        if not (r / "near/COMPLETE").exists(): raise SystemExit(f"{r.name} is not complete")
        with np.load(r / "retrieval_gpu/candidates.npz") as z: k = K(z["a"], z["b"], np.maximum(z["variant"], 0))
        i = np.searchsorted(ks, k); ok = (i < len(ks)) & (ks[np.minimum(i, len(ks) - 1)] == k); seen[o[i[ok]]] = True
        for f in sorted((r / "near").glob("g????.npz")):
            z = np.load(f); m = len(z["a"])
            for s in range(0, m, 256):
                p = r / "decided" / f"{f.stem}_{s:08d}.pkl"
                if not p.exists(): raise SystemExit(f"not decided: {p}")
                R = pickle.load(open(p, "rb")); assert len(R) == min(256, m - s), p
                vr = {(int(a), int(b)): int(v) for a, b, v in zip(z["a"][s:s + 256], z["b"][s:s + 256], z["variant"][s:s + 256])}
                for x in R: best[(x[0], x[1])] = (x, vr[(x[0], x[1])])      # the last round, with the hash and exact channels, has the final word
    if not seen.all(): raise SystemExit(f"{int((~seen).sum())} pairs of the final list were never checked")
    pk = C["a"].astype(np.int64) << 28 | C["b"].astype(np.int64); po = np.argsort(pk); ps = pk[po]; rows, cand = [], []
    for (a, b), (x, v) in best.items():
        j = np.searchsorted(ps, a << 28 | b)
        if j >= len(ps) or ps[j] != a << 28 | b: T["not_in_final_list"] += 1; continue
        i = int(po[j]); g = lambda n: int(C[n][i]) if C[n][i] >= 0 else None; T["opened"] += 1; T["errors" if x[2] is None else x[2]["tier"]] += 1; cand.append((a, b, int(C["exact"][i]), g("hamming"), g("votes"), list(verify.features.PERM)[C["variant"][i]] if C["variant"][i] >= 0 else None, "done" if x[2] else "error"))
        if x[2]: rows.append((a, b, fp, *[json.dumps(x[2][c]) if c == "matrix" and c in x[2] else x[2].get(c) for c in verify.COLS]))
    with con:
        con.execute("DELETE FROM matches"); con.execute("DELETE FROM candidates"); con.executemany("INSERT INTO candidates(a,b,exact,hamming,votes,variant,status) VALUES(?,?,?,?,?,?,?)", cand); con.executemany(f"INSERT INTO matches(a,b,config,{','.join(verify.COLS)}) VALUES({','.join('?' * (len(verify.COLS) + 3))})", rows)
    T["reject"] = T["pairs"] - T["strong"] - T["review"] - T["layout"] - T["errors"]; db.set_meta(con, "verify_stats", dict(T, config=fp)); print("MERGED", json.dumps(T))


if __name__ == "__main__": {"run": run, "merge": merge}[sys.argv[1]]()
