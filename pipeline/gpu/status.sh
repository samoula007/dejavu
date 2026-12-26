#!/bin/bash
# one-look status of the full run
R=/root/w/results; date -u +%T; cat $R/search_all.txt $R/rounds.txt | tail -8; for r in /root/w/rounds/r??; do echo "$(basename $r): $(grep -c 'near the bar' $r/near.log) of $(grep -o '[0-9]* groups' $r/near.log | head -1) matched; $(tail -1 $r/decide.log)"; done; tr '\r' '\n' < $R/search.log | grep -o 'local.*block' | tail -1; pgrep -f 'drive.py|rounds.py|near.py|decide.py' | wc -l; df -h / | tail -1 | awk '{print "disk free",$4}'; echo mem $(( ($(cat /sys/fs/cgroup/memory/memory.usage_in_bytes)-$(grep '^total_cache ' /sys/fs/cgroup/memory/memory.stat | cut -d' ' -f2))/1000000000 )) GB real, $(grep 'oom_kill ' /sys/fs/cgroup/memory/memory.oom_control)
grep -lE 'Traceback|OutOfMemory|FAILED' $R/search.log $R/rounds.txt /root/w/rounds/r??/*.log 2>/dev/null
exit 0
