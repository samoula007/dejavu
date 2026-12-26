"""On a CPU pod: take blocks of near-bar pairs from the main pod's rounds, last first, decide them with mfcir's own code, send the answers back.
helper.py MAIN_SSH ROUNDS_DIR     MAIN_SSH e.g. "root@1.2.3.4 -p 1234" ; paths are the same as on the main pod"""
import common, sys, os, time, glob, pickle, sqlite3, subprocess, multiprocessing as mp, numpy as np
from pathlib import Path
from mfcir import config
import verify_gpu as V
H = sys.argv[1].split(); O = Path(sys.argv[2]); W = int(os.environ.get("WORKERS", 32)); S = ["ssh", "-i", "/root/.ssh/helper", "-o", "StrictHostKeyChecking=accept-new", "-o", "LogLevel=ERROR", *H[1:]]
def sync(*a): return subprocess.run(["rsync", "-a", "-e", " ".join(S), *a]).returncode
def remote(c, inp=None, **k): return subprocess.run([*S, H[0], c], input=inp, stdout=subprocess.PIPE, **k).stdout
def main():
    O.mkdir(parents=True, exist_ok=True); assert sync(f"{H[0]}:{O}/light.sqlite", f"{O}/light.sqlite") == 0; con = sqlite3.connect(O / "light.sqlite"); cfg = config.load(data_dir=str(O / "cfg")); common.frozen(cfg); mine, n, t0, idle = set(), 0, time.time(), 0
    with mp.get_context("spawn").Pool(W, V._init, (cfg,)) as pool:
        while True:
            sync("--include=r??/", "--include=near/", "--include=near/g????.npz", "--exclude=*", f"{H[0]}:{O}/", f"{O}/"); have = set(remote(f"cd {O} && ls r??/decided/*.pkl 2>/dev/null; true").decode().split()); todo = []
            for f in sorted(O.glob("r??/near/g????.npz")):
                r = f.parent.parent.name; m = len(np.load(f)["a"]); todo += [(r, f, s) for s in range(0, m, 256) if f"{r}/decided/{f.stem}_{s:08d}.pkl" not in have and (r, f.stem, s) not in mine]
            todo = todo[::-1][:max(4, W // 4)]      # last first: the main pod works from the front
            if not todo:
                idle += 1
                if b"ALL ROUNDS DONE" in remote("cat /root/w/results/rounds.txt"): break
                time.sleep(4); continue
            jobs, paths = [], set()
            for r, f, s in todo:
                z = np.load(f); a, b, h, v = (z[x][s:s + 256] for x in ("a", "b", "hamming", "variant")); ids = sorted({int(x) for x in (*a, *b)}); info = {x[0]: (x[1], tuple(x[2:])) for x in con.execute(f"SELECT p.panel_id,f.path,p.x,p.y,p.w,p.h FROM panels p JOIN figures f USING(figure_id) WHERE p.panel_id IN({','.join('?' * len(ids))})", ids)}
                paths |= {x[0] for x in info.values()}; jobs.append((r, f.stem, s, [(int(x), int(y), *info[int(x)], *info[int(y)], V.NAMES[c] if c >= 0 else None, int(q) if q >= 0 else None) for x, y, q, c in zip(a, b, h, v)])); mine.add((r, f.stem, s))
            want = [p for p in sorted(paths) if not os.path.exists(p)]
            if want: subprocess.run(["tar", "x", "-C", "/"], input=remote("cd /root/w/gpu && python3 packs.py tar x /workspace/packs", ("\n".join(want) + "\n").encode()), check=True)
            lost = [p for p in want if not os.path.exists(p)]; assert not lost, lost[:3]
            res = [(r, g, s, [pool.apply_async(V._decide, (J[q:q + 4],)) for q in range(0, len(J), 4)]) for r, g, s, J in jobs]
            for r, g, s, rs in res:
                R = [x for q in rs for x in q.get()]; d = O / "out" / r / "decided"; d.mkdir(parents=True, exist_ok=True); t = d / f"{g}_{s:08d}.tmp"; t.write_bytes(pickle.dumps(R)); t.rename(t.with_suffix(".pkl")); n += len(R)
            sync("--exclude=*.tmp", f"{O}/out/", f"{H[0]}:{O}/"); print(time.strftime("%T"), "decided", n, f"{n / (time.time() - t0):.0f}/s", flush=True)
    print("HELPER DONE", n)
if __name__ == "__main__": main()
