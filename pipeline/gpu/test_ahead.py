"""Searching ahead year by year must give the same candidates as one search. usage: test_ahead.py DIR"""
import common, sys, shutil, numpy as np
from mfcir import config
import retrieve_gpu as R
d = sys.argv[1]; c = config.load(data_dir=d); c["workers"] = 2; out = []; c["retrieval"]["shard_descriptors"] = 60_000
for ahead in (False, True):
    shutil.rmtree(d + "/retrieval_gpu/answers", ignore_errors=True)
    if ahead: [R.run(c, y) for y in (2018, 2020, 2022)]
    print(R.run(c)["clock"]); z = np.load(d + "/retrieval_gpu/candidates.npz"); out.append({(int(a), int(b)): int(v) for a, b, v in zip(z["a"], z["b"], z["votes"])})
a, b = out; print("one search", len(a), "| ahead", len(b), "| shared", len(a.keys() & b.keys()), "| lost with 6+ votes:", sum(v >= 6 for k, v in a.items() if k not in b))
