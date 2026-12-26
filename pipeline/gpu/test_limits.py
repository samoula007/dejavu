"""Small memory must not change results: many tiny shards searched in one pass or several, pairs checked in one group or many, with a hard kill in between. usage: test_limits.py DIR"""
import common, sys, os, signal, shutil, time, subprocess, numpy as np
from pathlib import Path
from mfcir import config, db
def cfg_(d): c = config.load(data_dir=d); c["workers"] = 9; c["retrieval"]["shard_descriptors"] = 400_000; return c
def flagged(d): return {tuple(r) for r in db.connect(cfg_(d)).execute("SELECT a,b,tier,ncc FROM matches")}
if __name__ == "__main__":
    import retrieve_gpu, verify_gpu
    d = sys.argv[1]
    if len(sys.argv) > 2: c = cfg_(d); c["hold_files"] = 2; verify_gpu.run(c); sys.exit()
    R = []
    for n in (99, 2, 1): c = cfg_(d); c["shards_per_pass"] = n; st = retrieve_gpu.run(c); z = np.load(d + "/retrieval_gpu/candidates.npz"); R.append({k: z[k].copy() for k in z.files}); print("shards per pass", n, "shards", st["shards"], "candidates", len(z["a"]), flush=True)
    print("candidates identical across passes:", all(np.array_equal(R[0][k], x[k]) for x in R[1:] for k in R[0]))
    verify_gpu.run(cfg_(d)); one = flagged(d); con = db.connect(cfg_(d)); con.execute("DELETE FROM meta WHERE key='verify_done'"); con.commit()
    p = subprocess.Popen([sys.executable, __file__, d, "child"], start_new_session=True, stderr=subprocess.DEVNULL); done = 0
    while p.poll() is None and done < 3: time.sleep(.2); done = len((db.get_meta(con, "verify_done") or {}).get("groups", []))
    k = p.poll() is None
    if k: os.killpg(p.pid, signal.SIGKILL)
    c = cfg_(d); c["hold_files"] = 2; st = verify_gpu.run(c); print("pair checking killed after", done, "groups:", k, "| resumed result identical:", flagged(d) == one, "| pairs counted", st["pairs"], "of", len(R[0]["a"]), "errors", st["errors"])
