"""near.py DIR [fresh] : pair matching on the GPU; writes the pairs near the bar for decide.py"""
import common, sys, os, shutil
from pathlib import Path
from mfcir import config, db
if __name__ == "__main__":
    import verify_gpu
    c = config.load(data_dir=sys.argv[1]); c["workers"] = int(os.environ.get("WORKERS", 9))
    if os.environ.get("HOLD"): c["hold_files"] = int(os.environ["HOLD"])
    if len(sys.argv) > 2:
        con = db.connect(c); con.execute("DELETE FROM meta WHERE key='verify_done'"); con.commit(); [shutil.rmtree(Path(sys.argv[1]) / x, ignore_errors=True) for x in ("near", "decided")]
    print(verify_gpu.run(c, near_only=True))
