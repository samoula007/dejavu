#!/bin/bash
# waitfor.sh SECONDS PATTERN FILE : returns when the pattern appears, something failed, or time is up
for i in $(seq $(($1/5))); do grep -qE "$2" $3 2>/dev/null && break; grep -qlE 'Traceback|OutOfMemory|FAILED' /root/w/results/search.log /root/w/results/rounds.txt /root/w/rounds/r??/*.log 2>/dev/null && { echo PROBLEM; break; }; sleep 5; done; /root/w/gpu/status.sh
