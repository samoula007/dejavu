#!/bin/bash
# rounds on the reference corpus processed by year must equal the original code's results
cd /root/w/gpu; N=/root/w/ref.years; O=/root/w/ref.rounds; rm -rf $O; mkdir $O; python3 reset.py $N; export WORKERS=4
python3 retrieve_gpu.py $N 2020 > /dev/null 2>&1; LEAST=1 python3 rounds.py run $N $O > $O.log 2>&1 & sleep 25; python3 drive.py $N gpu retrieve 2>&1 | grep -oE '"candidates": [0-9]+|"config.*'; touch $O/SEARCH_DONE; wait; cat $O.log; python3 rounds.py merge $N $O; python3 compare_ref.py /root/w/ref $N | grep -E '^(ALL|LOST|PASS|FAIL|tier)|only old'
