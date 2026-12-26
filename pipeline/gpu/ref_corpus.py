"""Reference corpus: real papers plus altered copies of their images, in one mfcir database. usage: ref_corpus.py DIR PER_MONTH REPS"""
import common, sys, random, json, csv, datetime as dt
from pathlib import Path
import numpy as np, cv2
from mfcir import config, pmc, db, imgio, panels, synth
D, per, reps = Path(sys.argv[1]).resolve(), int(sys.argv[2]), int(sys.argv[3]); cfg = config.load(data_dir=str(D)); con = db.connect(cfg)
if con.execute("SELECT count(*) FROM frame").fetchone()[0] < 5000:      # Europe PMC needs about 30 s per 1,000 papers
    for m in ("2014-10", "2016-04", "2017-11", "2019-05", "2020-09", "2022-03"): pmc.frame(cfg, m, m)
if not con.execute("SELECT count(*) FROM retracted").fetchone()[0]: pmc.retractions(cfg) 
rng = random.Random(11); ids = []
for y, in con.execute("SELECT DISTINCT year FROM frame").fetchall():
    L = [r[0] for r in con.execute("SELECT pmcid FROM frame WHERE year=? AND pmcid NOT IN(SELECT pmcid FROM retracted WHERE pmcid IS NOT NULL) ORDER BY pmcid", (y,))]; ids += rng.sample(L, min(per, len(L)))
with con: con.executemany("INSERT OR IGNORE INTO articles(article_id,pmid,doi,title,journal,year,pub_date,source,arm,status) SELECT pmcid,pmid,doi,title,journal,year,pub_date,'pmc','random','pending' FROM frame WHERE pmcid=?", [(i,) for i in ids])
pmc.fetch(cfg, 24); src = []; rows = con.execute("SELECT f.figure_id,f.path,a.article_id,a.pub_date FROM figures f JOIN articles a USING(article_id) WHERE a.pub_date>='2014' ORDER BY f.figure_id").fetchall(); rng.shuffle(rows); seen = set()
for r in rows:
    if r["article_id"] in seen: continue
    try: im = imgio.read(r["path"])
    except imgio.ImageError: continue
    g = imgio.gray(im); B = panels.split(g, cfg["min_side"]); i = rng.randrange(len(B))
    if panels.triage(imgio.crop(im, B[i]), cfg["min_side"]) != "photo": continue
    seen.add(r["article_id"]); src.append((r["figure_id"], i, r["pub_date"], np.ascontiguousarray(imgio.crop(g, B[i]))))
    if len(src) >= 700: break
truth = []; k = 0; out = D / "originals"
for rep in range(reps):
    for fam in synth.FAMILIES:
        f, i, d, g = src[k % len(src)]; oth = [src[rng.randrange(len(src))][3] for _ in range(3)] if "montage" in fam else []; a = f"ALT{k:05d}"; k += 1; y = max(int(d[:4]) + 2, 2018)
        im = synth.make(fam, g, rng.randrange(1 << 31), oth); (out / a).mkdir(parents=True, exist_ok=True); cv2.imwrite(str(out / a / "x.png"), im); truth.append((a, fam, f, i))
        with con:
            con.execute("INSERT OR IGNORE INTO articles(article_id,title,year,pub_date,source,arm,status) VALUES(?,?,?,?,'synth','random','ok')", (a, fam, y, f"{y}-06-15")); con.execute("INSERT OR IGNORE INTO figures(figure_id,article_id,path,source,caption) VALUES(?,?,?,'multicare','altered copy')", (a + "_0", a, str(out / a / "x.png")))
csv.writer(open(D / "truth.csv", "w", newline="")).writerows(truth); print("articles", len(ids), "sources", len(src), "altered", len(truth), "figures", con.execute("SELECT count(*) FROM figures").fetchone()[0])
