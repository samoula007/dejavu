"""Contact sheet of flagged pairs, to look at. usage: show_pairs.py OUT.jpg DIR [SQL condition]"""
import common, sys, numpy as np, cv2
from mfcir import config, db, imgio
con = db.connect(config.load(data_dir=sys.argv[2])); q = """SELECT m.a,m.b,m.tier,m.ncc,fa.path pa,fb.path pb,a.x ax,a.y ay,a.w aw,a.h ah,b.x bx,b.y by_,b.w bw,b.h bh,a.article_id aa,b.article_id ab FROM matches m JOIN panels a ON a.panel_id=m.a JOIN panels b ON b.panel_id=m.b JOIN figures fa ON fa.figure_id=a.figure_id JOIN figures fb ON fb.figure_id=b.figure_id WHERE m.tier!='reject' AND """ + (sys.argv[3] if len(sys.argv) > 3 else "1") + " ORDER BY m.ncc LIMIT 16"
rows = []; S = 230
def tile(p, b):
    g = imgio.gray(imgio.crop(imgio.read(p), b)); g = imgio.fit(g, S)[0]; o = np.full((S, S), 90, np.uint8); o[:g.shape[0], :g.shape[1]] = g; return o
for r in con.execute(q):
    t = np.hstack([tile(r["pa"], (r["ax"], r["ay"], r["aw"], r["ah"])), tile(r["pb"], (r["bx"], r["by_"], r["bw"], r["bh"]))]); c = np.full((22, t.shape[1]), 255, np.uint8); cv2.putText(c, f"{r['aa']} {r['ab']} {r['tier']} {r['ncc']:.2f}", (3, 15), 0, .42, 0, 1, cv2.LINE_AA); rows.append(np.vstack([c, t]))
while len(rows) % 4: rows.append(np.zeros_like(rows[0]))
cv2.imwrite(sys.argv[1], np.vstack([np.hstack(rows[i:i + 4]) for i in range(0, len(rows), 4)])) if rows else print("none")
