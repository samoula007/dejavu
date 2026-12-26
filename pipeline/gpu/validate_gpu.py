"""mfcir.validate (the held-out sensitivity test) with its index on the GPU; altered copies, scoring and tables are mfcir's own."""
import common, numpy as np
from pathlib import Path
from mfcir import validate


def run(cfg, per_family=200, negatives=3000, split="test"):
    import torch, retrieve_gpu as R
    def cells(cfg, rows):
        c = np.load(Path(cfg["data_dir"]) / "retrieval_gpu" / "cells.npy"); return R.Cells(torch.from_numpy(c).to("cuda").float()) if len(c) > 1 else None
    validate.shared_cells, validate.LocalIndex = cells, R.Index; s = validate.run(cfg, split, per_family, negatives); print(validate.table(s)); return s
