"""rate.py DIR [SECONDS] : live download and SIFT rates and time left"""
import sqlite3, sys, time
c = sqlite3.connect(f"file:{sys.argv[1]}/mfcir.sqlite?mode=ro", uri=True, timeout=30); w = int(sys.argv[2]) if len(sys.argv) > 2 else 60
q = lambda: (c.execute("SELECT count(*) FROM articles WHERE status!='pending'").fetchone()[0], c.execute("SELECT count(*) FROM figures WHERE status!='pending'").fetchone()[0], c.execute("SELECT count(*) FROM panels WHERE kind='photo'").fetchone()[0])
n, f = c.execute("SELECT count(*) FROM articles").fetchone()[0], 0; a = q(); t = time.time(); time.sleep(w); b = q(); s = time.time() - t; r = [(y - x) / s for x, y in zip(a, b)]; figs = c.execute("SELECT count(*) FROM figures").fetchone()[0]; tot = figs / b[0] * n
print(f"papers {b[0]}/{n} at {r[0]:.0f}/s, {(n-b[0])/max(r[0],.01)/60:.0f} min left | figures {b[1]}/~{tot:.0f} at {r[1]:.0f}/s, {(tot-b[1])/max(r[1],.01)/60:.0f} min left | images {b[2]} at {r[2]:.0f}/s")
