"""Old pipeline vs new on the same corpus. usage: compare_ref.py REF_DIR NEW_DIR"""
import common, sys, csv, numpy as np
from collections import Counter, defaultdict
from pathlib import Path
from mfcir import config, db
def load(d):
    con = db.connect(config.load(data_dir=d)); P = {r[0]: (r[1], r[2]) for r in con.execute("SELECT panel_id,figure_id,idx FROM panels")}; key = lambda a, b: tuple(sorted((P[a], P[b])))
    f = Path(d) / "retrieval_gpu" / "candidates.npz"; cand = con.execute("SELECT a,b FROM candidates").fetchall()
    if f.exists(): z = np.load(f); cand = zip(z["a"].tolist(), z["b"].tolist())
    return {key(a, b) for a, b in cand}, {key(r[0], r[1]): (r[2], r[3]) for r in con.execute("SELECT a,b,tier,ncc FROM matches WHERE tier!='reject'")}, {P[r[0]]: r[1] for r in con.execute("SELECT panel_id,kind FROM panels")}
(c0, m0, k0), (c1, m1, k1) = load(sys.argv[1]), load(sys.argv[2]); T = list(csv.reader(open(Path(sys.argv[1]) / "truth.csv"))); fam = defaultdict(Counter); lost, won = [], []; tk = set()
for a, f, s, i in T:
    k = tuple(sorted(((a + "_0", 0), (s, int(i))))); tk.add(k); c = fam[f]; c["n"] += 1; c["ret0"] += k in c0; c["ret1"] += k in c1; o, n = m0.get(k, ("-",))[0], m1.get(k, ("-",))[0]; c["str0"] += o == "strong"; c["str1"] += n == "strong"; c["any0"] += o != "-"; c["any1"] += n != "-"
    if o != "-" and n == "-": lost.append((f, k, m0[k]))
    if o == "-" and n != "-": won.append((f, k, m1[k]))
print(f"{'alteration':28} n   retrieved old/new  strong old/new  flagged old/new"); tot = Counter()
for f, c in fam.items(): tot += c; print(f"{f:28} {c['n']:3} {c['ret0']:5}/{c['ret1']:<5} {c['str0']:8}/{c['str1']:<5} {c['any0']:8}/{c['any1']:<5}")
print(f"{'ALL':28} {tot['n']:3} {tot['ret0']:5}/{tot['ret1']:<5} {tot['str0']:8}/{tot['str1']:<5} {tot['any0']:8}/{tot['any1']:<5}")
print("LOST by new:", len(lost), lost[:12]); print("GAINED by new:", len(won), won[:12]); print("panel kinds differ:", sum(k0[p] != k1.get(p) for p in k0), "of", len(k0)); print("candidates old/new/shared:", len(c0), len(c1), len(c0 & c1))
o0, o1 = {k: v for k, v in m0.items() if k not in tk}, {k: v for k, v in m1.items() if k not in tk}; print("other flagged pairs old/new/shared:", len(o0), len(o1), len(o0.keys() & o1.keys())); print(" only old:", [(k, o0[k]) for k in o0.keys() - o1.keys()][:8]); print(" only new:", [(k, o1[k]) for k in o1.keys() - o0.keys()][:8])
same = [abs(m0[k][1] - m1[k][1]) for k in m0.keys() & m1.keys()]; print("tier changes among shared:", sum(m0[k][0] != m1[k][0] for k in m0.keys() & m1.keys()), "of", len(same), "largest score difference", max(same, default=0))
ok = not lost and not (o0.keys() - o1.keys()) and max(same, default=0) == 0 and all(m0[k][0] == m1[k][0] for k in m0.keys() & m1.keys()); print("PASS: nothing the original flags is lost, all shared scores identical" if ok else "FAIL"); sys.exit(not ok)
