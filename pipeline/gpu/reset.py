"""reset.py DIR... : forget search and comparison results, keep figures and features"""
import common, sys, shutil
from mfcir import config, db
for d in sys.argv[1:]:
    con = db.connect(config.load(data_dir=d))
    with con: [con.execute(q) for q in ("DELETE FROM candidates", "DELETE FROM matches", "DELETE FROM meta WHERE key='verify_done'", "UPDATE figures SET caption='altered copy' WHERE source='multicare'")]
    [shutil.rmtree(f"{d}/{x}", ignore_errors=True) for x in ("retrieval", "retrieval_gpu")]
