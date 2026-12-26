#!/bin/bash
# search each year as soon as it and all earlier years are finished; pack its figures
cd /root/w/gpu; D=/root/w/all; mkdir -p /workspace/packs
for y in 2019 2020 2021 2022 2023 2024 2025; do
  while [ "$(python3 -c "import sqlite3;c=sqlite3.connect('file:$D/mfcir.sqlite?mode=ro',uri=True,timeout=60);print(c.execute('''SELECT (SELECT count(*) FROM articles WHERE year<=$y AND status='pending')+(SELECT count(*) FROM figures f JOIN articles a USING(article_id) WHERE a.year<=$y AND f.status='pending')''').fetchone()[0])")" != 0 ]; do sleep 5; done
  while pgrep -f "process_gpu.py $D $y" > /dev/null; do sleep 2; done
  python3 fetch_ids.py $D "status='error' AND year<=$y" | tail -20      # failed papers first, so that this year does not change later
  for z in $(python3 -c "import sqlite3;print(*[r[0] for r in sqlite3.connect('$D/mfcir.sqlite',timeout=60).execute('''SELECT DISTINCT a.year FROM figures f JOIN articles a USING(article_id) WHERE a.year<=$y AND f.status=\"pending\"''')])"); do WORKERS=3 python3 process_gpu.py $D $z > /dev/null 2>&1; done
  echo "$(date +%T) search through $y"; python3 retrieve_gpu.py $D $y 2>&1 | tr '\r' '\n' | grep -E 'search|rror'
done; echo ALL AHEAD DONE
