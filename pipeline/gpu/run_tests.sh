#!/bin/bash
# mfcir's own 93 tests. Containers report the host's CPUs, so a smaller count is given or dozens of workers start. About 3 minutes.
cd "$(dirname "$0")/../mfcir_full_v060"; mkdir -p /tmp/cpus; echo 'import os; os.cpu_count = lambda: 4' > /tmp/cpus/sitecustomize.py
PYTHONPATH=/tmp/cpus OMP_NUM_THREADS=1 python3 -m pytest -q -p no:cacheprovider
