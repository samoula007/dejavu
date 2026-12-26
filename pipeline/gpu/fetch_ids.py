"""fetch_ids.py DIR : try the failed papers again, one by one"""
import common, sys
from pathlib import Path
from mfcir import config, db, pmc
con = db.connect(config.load(data_dir=sys.argv[1]))
Q = "status='error'" if len(sys.argv) < 3 else sys.argv[2]
for p, in con.execute(f"SELECT article_id FROM articles WHERE {Q}").fetchall():
    try:
        r = pmc.fetch_one(p, Path(sys.argv[1]) / "originals")
        with con: pmc.store(con, p, r)
        print(p, r["status"], len(r.get("figs", [])))
    except Exception as e: print(p, "STILL FAILS", type(e).__name__, e)
