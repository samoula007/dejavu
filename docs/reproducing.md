# Reproducing the results

## 1. The classification

Every count in the README can be recomputed from `data/public/dejavu_pairs.csv`. That table is generated from the private frozen working file:

```sh
cd web && FREEZE_DIR=/path/to/private/freeze node --no-warnings scripts/public-data.ts
```

The script checks the working file against `data/freeze_2026-12-25/SHA256SUMS` before writing anything.

## 2. Run the detection again

Two implementations exist; the GPU one finds every pair the reference one finds, plus a few more. Use either; the settings must stay at fingerprint `c63169485d06` (`pipeline/mfcir/config.yaml`).

- **Reference implementation, on a Mac:** follow [`pipeline/mfcir/README.md`](../pipeline/mfcir/README.md). It needs an external SSD with 350 GB free and takes about a week, most of it in the search step.
- **GPU implementation (used for the published run):** follow [`pipeline/gpu/RUN.md`](../pipeline/gpu/RUN.md). It needs a CUDA 12.8+ machine with a 24 GB+ GPU, 16+ vCPUs, 60 GB+ RAM and 500 GB of disk. The published run took about 3 hours on one RTX 6000 Ada.
  - Run `gpu/check_ref.sh` before the real run. It must end in `PASS`: it confirms the GPU path loses none of the reference implementation's detections on the altered-copy corpus.
  - `gpu/pod.sh` is a helper for a rented machine reached over SSH. It reads `POD_HOST` and `POD_PORT` from a `gpu/pod.env` file that you create, and which must never be committed.

Both write `results/` (candidate pairs, summary) and `review/review_*.html`. The review files are self-contained pages, holding the matched panels, the aligned overlays and both articles' metadata. They contain patient images and author names, so keep them private.
