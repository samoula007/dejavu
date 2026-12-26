#!/bin/bash
# rerounds.sh HOLD : restart pair checking with another memory setting; finished rounds stay, the unfinished one is redone in full
cd /root/w/gpu; O=/root/w/rounds
pkill -f '^python3 rounds.py run'; pkill -f 'near.py /root/w/rounds'; sleep 1
for r in $O/r??; do [ -f $r/near/COMPLETE ] || { pkill -f "decide.py work $r"; sleep 1; echo "redo $(basename $r)"; rm -rf $r; }; done
[ -f $O/used_01.json ] || python3 - <<'P'
import json, glob, os, numpy as np
# round 1 finished but its block list was not written yet: rebuild it from its candidates
O = "/root/w/rounds"; z = np.load(O + "/r01/retrieval_gpu/candidates.npz"); have = set(z["b"].tolist()); U = set(json.load(open(O + "/used_00.json"))); L = [f for f in glob.glob("/root/w/all/retrieval_gpu/answers/*.npz") if "tmp" not in f and f not in U and set(np.unique(np.load(f)["q"]).tolist()) <= have]; json.dump(L, open(O + "/used_01.json", "w")); print("round 1 blocks", len(L), "pairs", sum(len(np.load(f)["q"]) for f in L), "of", len(z["a"]))
P
PACKS=/workspace/packs HOLD=$1 WORKERS=13 LEAST=25 nohup setsid nice -n 5 python3 rounds.py run /root/w/all $O >> /root/w/results/rounds.txt 2>&1 < /dev/null &
