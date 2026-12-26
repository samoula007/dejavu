"""Pair checking at volume: the real candidate mix repeated R times. usage: bench_pairs.py SRC_DIR WORK_DIR R"""
import common, sys, os, shutil, json, numpy as np
from pathlib import Path
from mfcir import config
if __name__ == "__main__":
    import verify_gpu
    s, d, R = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]); shutil.rmtree(d, ignore_errors=True); (d / "retrieval_gpu").mkdir(parents=True); os.symlink(s / "features", d / "features"); [shutil.copy(f, d) for f in s.glob("mfcir.sqlite*")]
    z = dict(np.load(s / "retrieval_gpu" / "candidates.npz")); np.savez(d / "retrieval_gpu" / "candidates.npz", **{k: np.tile(v, R) for k, v in z.items()}); cfg = config.load(data_dir=str(d)); cfg["workers"] = int(os.environ.get("WORKERS", 9)); r = verify_gpu.run(cfg); print(json.dumps(r)); print(f"{r['pairs']/r['seconds']:.0f} pairs/s")
