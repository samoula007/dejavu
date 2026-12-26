"""integrity.py DIR : is anything missing, duplicated or cut short? Read-only."""
import common, sys, os, sqlite3, numpy as np
from collections import Counter
from pathlib import Path
D = Path(sys.argv[1]); c = sqlite3.connect(f"file:{D}/mfcir.sqlite?mode=ro", uri=True, timeout=120); q = lambda s: c.execute(s).fetchall(); bad = 0
def say(ok, *a): global bad; bad += not ok; print("OK  " if ok else "BAD ", *a)
fr, ar = q("SELECT count(*) FROM frame WHERE pmcid NOT IN (SELECT pmcid FROM retracted WHERE pmcid IS NOT NULL)")[0][0], q("SELECT count(*) FROM articles")[0][0]; say(fr == ar, "papers listed", fr, "= papers in the work list", ar); print("     papers by status", dict(q("SELECT status,count(*) FROM articles GROUP BY 1")))
print("     figures by status", dict(q("SELECT status,count(*) FROM figures GROUP BY 1")), "unreadable:", q("SELECT note,count(*) FROM figures WHERE status='error' GROUP BY 1 ORDER BY 2 DESC LIMIT 5"))
say(not q("SELECT count(*) FROM (SELECT figure_id FROM figures WHERE status='done' EXCEPT SELECT figure_id FROM panels)")[0][0], "every finished figure has its panels")
P = {r[0]: r[1:] for r in q("SELECT panel_id,featfile,n_kp FROM panels WHERE featfile IS NOT NULL")}; F = sorted({v[0] for v in P.values()}); say(all((D / "features" / f).exists() for f in F), "feature files present:", len(F)); w = {}
for f in F:
    try:
        i, n = np.load(D / "features" / f"w_{f[2:8]}.n.npy"); d = np.load(D / "features" / f"w_{f[2:8]}.desc.npy", mmap_mode="r"); k = np.load(D / "features" / f"w_{f[2:8]}.kp.npy", mmap_mode="r")
        if not (len(d) == len(k) == n.sum()): say(False, "length mismatch", f)
        with np.load(D / "features" / f) as z: m = z["n"]; a = z["pid"]; L = z["ang"].shape[0]
        if L != m.sum() or not np.array_equal(a, i): say(False, "index and full features disagree", f)
        for p, x in zip(a.tolist(), m.tolist()):
            if P.get(p) == (f, x): w[p] = 1
    except Exception as e: say(False, f, type(e).__name__, e)
say(len(w) == len(P), "images whose saved features match the database:", len(w), "of", len(P)); x = {"f_" + p.name[2:8] + ".npz" for p in (D / "features").glob("w_*.n.npy")} - set(F); say(True, "leftover files from interrupted batches (unused):", len(x), sorted(x)[:5]); print("RESULT:", "nothing missing" if not bad else f"{bad} PROBLEMS")
