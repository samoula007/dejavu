#!/bin/bash
# reference corpus processed year by year, then searched at once and ahead
cd /root/w/gpu; N=/root/w/ref.years; rm -rf $N; mkdir $N; cp /root/w/ref/mfcir.sqlite $N/
python3 - <<P
import sqlite3
c=sqlite3.connect("$N/mfcir.sqlite")
for t in ("panels","candidates","matches"): c.execute("DELETE FROM "+t)
c.execute("DELETE FROM meta WHERE key='verify_done'"); c.execute("UPDATE figures SET status='pending'"); c.commit(); print([r[0] for r in c.execute("SELECT DISTINCT year FROM articles ORDER BY 1")])
P
for y in $(python3 -c "import sqlite3; print(*[r[0] for r in sqlite3.connect('$N/mfcir.sqlite').execute('SELECT DISTINCT year FROM articles ORDER BY 1')])"); do WORKERS=3 python3 process_gpu.py $N $y > /dev/null 2>&1; done
python3 test_ahead.py $N 2>&1 | grep -vE 'INFO|block' | tail -6
WORKERS=5 python3 drive.py $N gpu verify > /dev/null 2>&1; python3 compare_ref.py /root/w/ref $N | grep -E '^(ALL|LOST|PASS|FAIL)|only old|kinds'
