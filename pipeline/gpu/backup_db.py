"""backup_db.py DIR OUT : consistent copy of the live database on the network drive"""
import sqlite3, sys, os
a, b = sqlite3.connect(f"file:{sys.argv[1]}/mfcir.sqlite?mode=ro", uri=True, timeout=120), sqlite3.connect("/root/backup.tmp"); a.backup(b, pages=20000); b.close(); os.system(f"cp /root/backup.tmp {sys.argv[2]}.part && mv {sys.argv[2]}.part {sys.argv[2]} && rm /root/backup.tmp"); print("backup", round(os.path.getsize(sys.argv[2]) / 1e9, 2), "GB")
