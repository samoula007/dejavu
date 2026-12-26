# Frozen working file (kept private)

The classification was frozen on 25 December 2026 in a working file, `DejaVu_Final.csv` (with `DejaVu_Final.json` and an `audit/` folder of earlier decisions). That file holds every reviewer's raw working notes and earlier draft categories, so it is not published.

This folder keeps its `manifest.json` (counts and checksums) and `SHA256SUMS`. Anyone given the working file can check that it is the frozen version with `shasum -a 256 -c SHA256SUMS`.

The public table, `data/public/dejavu_pairs.csv`, is generated from it by `web/scripts/public-data.ts`, which refuses to run if the working file differs from its checksum.
