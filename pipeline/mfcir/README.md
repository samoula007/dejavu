# MedForensics CIR 0.6.0: reference implementation

Finds the same image in different case reports and lists the candidate pairs, with a score and a tier for each. It makes no judgement about the pairs; their classification is described in `docs/` at the root of this repository.

All thresholds are in `config.yaml`, fixed at configuration fingerprint `c63169485d06`. The run script refuses to start with other settings.

## Requirements

- macOS (the scripts were written for a Mac), Python 3.11+.
- An external SSD with at least 350 GB free, formatted as APFS.

## Run

```bash
./run_full.sh /Volumes/NAME_OF_DRIVE
```

Run it without a drive name to list the connected drives. Everything is written to `mfcir_full_data` on that drive. If it stops, run the same command again: finished steps are skipped.

| Step | Rough time |
|---|---|
| List articles, fix the list | 1 hour |
| Download | 4 to 9 hours |
| Cut figures into panels, compute features | 3 hours |
| Search | 5 days |
| Compare candidates | 2 to 3 days |
| Reports and sensitivity test | a few hours |

The GPU implementation in `../gpu` does the same work in about 3 hours on one GPU.

## Output

`mfcir_full_data/results/` holds the candidate pairs and the run summary. `mfcir_full_data/review/` holds offline review pages, 250 pairs per file. **They contain patient images and author names: keep them private.**

## If something fails

| Message | Do this |
|---|---|
| `STOPPED: ...` | Follow the message, then run the same command again |
| `NOT reachable` | Try another network; some institutional networks block the download server |
| `disk I/O error` or `unable to open database file` | The drive was disconnected. Reconnect it and run the same command again |

## Contents

`config.yaml` all settings; `mfcir/` the software; `tests/` automatic tests (`pytest`).
