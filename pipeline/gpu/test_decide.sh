#!/bin/bash
# split decisions must equal the original code's results on the reference corpus
cd /root/w/gpu; N=${1:-/root/w/ref.new}; python3 reset.py $N; WORKERS=4 python3 drive.py $N gpu retrieve 2>&1 | grep -oE '"config.*'; WORKERS=4 python3 near.py $N fresh 2>&1 | tail -2; [ -f $N/near/COMPLETE ] || { echo NEAR FAILED; exit 1; }
(WORKERS=4 python3 decide.py work $N 0 2 2>&1 | tail -1) & (WORKERS=4 python3 decide.py work $N 1 2 2>&1 | tail -1) & wait; python3 decide.py merge $N; python3 compare_ref.py /root/w/ref $N | grep -E '^(ALL|LOST|PASS|FAIL|tier)|only old'
