#!/bin/bash
# after the load: integrity check, search, pair matching; decisions start as soon as there are pairs
cd /root/w/gpu; D=/root/w/all; R=/root/w/results; export PACKS=/workspace/packs WORKERS=16
while ! grep -q LOADED $R/load_b.log; do sleep 1; done
pkill -f '^/bin/bash ./ahead.sh'; pkill -f '^python3 retrieve_gpu.py'; sleep 1
python3 integrity.py $D > $R/integrity.txt 2>&1 & 
echo "$(date +%T) search"; python3 drive.py $D gpu retrieve > $R/search.log 2>&1 || { echo SEARCH FAILED; exit 1; }
wait; grep RESULT $R/integrity.txt; grep -q 'nothing missing' $R/integrity.txt || { echo STOPPED: integrity; exit 1; }
echo "$(date +%T) search done"
