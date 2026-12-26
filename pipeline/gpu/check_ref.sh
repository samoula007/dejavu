#!/bin/bash
# check_ref.sh REF_DIR : the no-lost-detections test on this machine. REF_DIR holds the original code's frozen results.
set -e; cd "$(dirname "$0")"; R=$(realpath "$1"); N=$R.new; rm -rf "$N"; mkdir "$N"; cp "$R/mfcir.sqlite" "$N/"
python3 - "$R" "$N" <<'P'
import sqlite3, sys
c = sqlite3.connect(sys.argv[2] + "/mfcir.sqlite")
for t in ("panels", "candidates", "matches"): c.execute("DELETE FROM " + t)
c.execute("DELETE FROM meta WHERE key='verify_done'"); c.execute("UPDATE figures SET status='pending', path=? || substr(path, instr(path, '/originals/'))", (sys.argv[1],)); c.commit()
P
python3 drive.py "$N" gpu 2>&1 | grep -E '^(process|retrieve|verify)|Error' | cut -c1-200; python3 compare_ref.py "$R" "$N"
