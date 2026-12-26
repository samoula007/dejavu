#!/bin/bash
# The full study. Usage: ./run_full.sh /Volumes/NAME_OF_DRIVE
# Safe to stop (Ctrl+C) and to start again with the same command: finished work is skipped.
set -euo pipefail
cd "$(dirname "$0")"
DRIVE="${1:-}"; DRIVE="${DRIVE%/}"
stop() { echo; echo "STOPPED: $1"; exit 1; }
[ -n "$DRIVE" ] || { echo "Usage: ./run_full.sh /Volumes/NAME_OF_DRIVE"; echo "Connected drives:"; ls /Volumes; exit 1; }
[ -d "$DRIVE" ] || stop "$DRIVE is not connected. Connected drives: $(ls /Volumes 2>/dev/null | tr '\n' ' ')"
DATA="$DRIVE/mfcir_full_data"
mkdir -p "$DATA/steps" 2>/dev/null || stop "cannot write to $DRIVE. If it is formatted for Windows (NTFS), reformat it as APFS in Disk Utility."
if [ "$(uname -s)" = Darwin ]; then
  FS="$(diskutil info "$DRIVE" 2>/dev/null | awk -F: '/Type \(Bundle\)/{gsub(/ /,"",$2);print $2}')"
  case "$FS" in apfs|hfs) ;; *) stop "the drive is formatted as '$FS'. This run writes over a million small files and needs APFS (Disk Utility, Erase, APFS). Erasing deletes what is on the drive.";; esac
fi
if [ ! -f "$DATA/steps/fetch" ]; then
  FREE=$(( ( $(df -k "$DRIVE" | awk 'NR==2{print $4}') + $(du -sk "$DATA" | cut -f1) ) / 1000000 ))
  [ "$FREE" -ge "${MIN_FREE_GB:-350}" ] || stop "$FREE GB available on $DRIVE; at least 350 GB is needed."
fi
if [ -z "${MFCIR_AWAKE:-}" ] && command -v caffeinate >/dev/null; then MFCIR_AWAKE=1 exec caffeinate -ims "$0" "$DRIVE"; fi
[ -f .venv/ready ] || { ./setup_mac.sh && touch .venv/ready; }
source .venv/bin/activate
mf() { python -m mfcir --data-dir "$DATA" "$@"; }
python - <<'P'
import sys
from mfcir import config
c = config.load(data_dir="/tmp/mfcir_check")
if config.fingerprint(c) != "c63169485d06":
    sys.exit("STOPPED: config.yaml differs from the settings that passed the final test (c63169485d06).")
P
once() {   # once NAME command...: runs a step, then marks it finished
  local n="$1"; shift
  [ -f "$DATA/steps/$n" ] && { echo "$n: already finished"; return; }
  echo; echo "=== $n   $(date '+%a %d %b %H:%M')"
  "$@"
  date > "$DATA/steps/$n"
}
download() {
  local i left
  for i in 1 2 3 4 5; do
    mf fetch --threads 12
    left=$(python -c "import sqlite3,sys;print(sqlite3.connect(sys.argv[1]).execute(\"SELECT count(*) FROM articles WHERE status IN('pending','error')\").fetchone()[0])" "$DATA/mfcir.sqlite")
    [ "$left" -le "${MAX_ERRORS:-400}" ] && return
    echo "$left articles did not download. Trying again in 5 minutes."; sleep "${PAUSE:-300}"
  done
  stop "$left articles still missing. Check the internet connection and run the same command again."
}
once check       mf doctor
once list        mf frame
once retracted   mf retractions
once fix_list    mf census
once fetch       download
once process     mf process
once search      mf retrieve
once compare     mf verify
once retracted2  mf retractions
once report      mf report
once review      mf review --plan --per-file 250
once sensitivity mf validate --split test --per-family 200 --negatives 3000
mf bundle
mf status
echo; echo "ALL DONE. Results: $DATA/upload_bundle.zip   Review files: $DATA/review"
