"""sample_near.py DIR OUT_DIR N : near-bar rate on N real candidate pairs from finished search blocks"""
import common, sys, os, glob, shutil, numpy as np
from pathlib import Path
from mfcir import config
if __name__ == "__main__":
    import verify_gpu, sqlite3
    D, O, N = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]); shutil.rmtree(O, ignore_errors=True); (O / "retrieval_gpu").mkdir(parents=True); os.symlink(D / "features", O / "features")
    s, d = sqlite3.connect(f"file:{D}/mfcir.sqlite?mode=ro", uri=True), sqlite3.connect(O / "mfcir.sqlite")
    for t in ("panels", "figures"): d.execute(next(r[0] for r in s.execute("SELECT sql FROM sqlite_master WHERE name=?", (t,))))
    d.executemany("INSERT INTO panels(panel_id,figure_id,article_id,x,y,w,h,kind,featfile) VALUES(?,?,?,?,?,?,?,?,?)", s.execute("SELECT panel_id,figure_id,article_id,x,y,w,h,kind,featfile FROM panels WHERE kind='photo'")); d.commit(); d.close()
    F = sorted(glob.glob(str(D / "retrieval_gpu/answers/*.npz")), key=os.path.getmtime)[-6:]; Z = [np.load(f) for f in F]; q, t, v, w = (np.concatenate([z[k] for z in Z]) for k in "qtvw"); print("answers", len(q), "images asking", len(set(q.tolist())), "pairs per image", round(len(q) / len(set(q.tolist())), 1), "votes", np.percentile(v, [1, 25, 50, 75, 99]))
    k = np.isin(q, np.random.default_rng(1).permutation(np.unique(q))[:max(1, N // 25)]); q, t, v, w = (x[k] for x in (q, t, v, w)); m = -np.ones(len(q), np.int64); np.savez(O / "retrieval_gpu/candidates.npz", a=np.minimum(q, t), b=np.maximum(q, t), exact=m * 0, hamming=m, votes=v, variant=w)
    c = config.load(data_dir=str(O)); c["workers"] = 10; import time; T = time.time(); r = verify_gpu.run(c, near_only=True); n = sum(len(np.load(f)["a"]) for f in glob.glob(str(O / "near/g*.npz"))); print(r, "NEAR", n, "of", r["pairs"], f"= {100*n/r['pairs']:.3f}%", round(time.time() - T), "s")
