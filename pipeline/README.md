# Detection pipeline

| Folder | What it is |
|---|---|
| `mfcir/` | MedForensics CIR 0.6.0, the reference implementation: listing, download, panel cutting, features, retrieval, verification, report and review files. All thresholds are in `mfcir/config.yaml`, frozen at fingerprint `c63169485d06`. Tests: `pytest` in `mfcir/`. |
| `gpu/` | The GPU implementation used for the published run (CUDA SIFT, GPU retrieval and verification). The GPU only discards pairs. Decisions close to a threshold are made by the reference implementation's own code. `check_ref.sh` must PASS before any run. See `gpu/RUN.md`. |

Both read and write the same database schema, and `gpu/` imports `mfcir/`. Keep the folders side by side.
