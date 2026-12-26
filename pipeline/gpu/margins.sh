#!/bin/bash
# margins.sh : reference result for several safety margins
for m in "1 15" "2 15" "2 25"; do set -- $m; export VOTE_MARGIN=$1 TOP_MARGIN=$2; python3 reset.py /root/w/ref.new; python3 drive.py /root/w/ref.new gpu retrieve verify > /tmp/m.txt 2>&1; echo "== votes -$1, top +$2: $(python3 compare_ref.py /root/w/ref /root/w/ref.new | grep -E '^(ALL|LOST|cand|other|PASS|FAIL)|only old' | cut -c1-170 | tr '\n' ';')"; done
