#!/bin/bash
# once all pairs are decided: merge (refuses if anything is missing), back up, then mfcir's own report, review files, sensitivity test and bundle
cd /root/w/gpu; R=/root/w/results; D=/root/w/all; export WORKERS=16 PACKS=/workspace/packs
while ! grep -q 'ALL ROUNDS DONE' $R/rounds.txt; do sleep 2; pgrep -f 'rounds.py run' > /dev/null || { sleep 5; grep -q 'ALL ROUNDS DONE' $R/rounds.txt || { echo "FAILED: rounds stopped"; exit 1; }; }; done
echo "$(date +%T) merge"; python3 rounds.py merge $D /root/w/rounds || { echo "FAILED: merge"; exit 1; }
python3 backup_db.py $D /workspace/backup_final.sqlite
echo "$(date +%T) report, review, sensitivity"; python3 full.py $D after 200 3000 2>&1 | tr '\r' '\n' | grep -vE '[0-9]+(\.[0-9]+)?(s/|it/|pair/s|img/s|shard/s)' > $R/after.txt; [ -f $D/validation/summary_test.json ] || { echo "FAILED: after"; tail -5 $R/after.txt; exit 1; }
echo "$(date +%T) FINAL STEPS DONE"
