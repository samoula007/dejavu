"""The whole run, resumable at every step: just start it again.
full.py DIR setup FRAME_DB [FRACTION]   build the work list from the paper list (FRACTION < 1: a random share of the papers, for the first check)
full.py DIR load                        only download + SIFT
full.py DIR run                         download + SIFT (overlapped, year by year), search, pair checking, tables
full.py DIR after [PER_FAMILY NEGATIVES] report, review files, sensitivity test, bundle"""
import common, sys, os, json, time, subprocess, random, sqlite3
from pathlib import Path
from mfcir import config, db, pmc
W = int(os.environ.get("WORKERS", 9))
def left(con, y=9999): return con.execute("SELECT count(*) FROM articles WHERE status='pending' AND coalesce(year,0)<=?", (y,)).fetchone()[0]
def main():
    D, cmd = Path(sys.argv[1]).resolve(), sys.argv[2]; cfg = config.load(data_dir=str(D)); cfg["workers"] = W; con = db.connect(cfg); con.execute("CREATE INDEX IF NOT EXISTS ix_case_art ON cases(article_id)"); con.commit(); T0 = time.time(); T = {}
    if cmd == "setup":
        con.execute("ATTACH ? AS src", (str(Path(sys.argv[3]).resolve()),)); f = float(sys.argv[4]) if len(sys.argv) > 4 else 1
        with con:
            for t in ("frame", "retracted"): con.execute(f"INSERT OR IGNORE INTO {t} SELECT * FROM src.{t}")
        con.execute("DELETE FROM meta WHERE key='census'"); con.commit()      # a longer list may be given later: new papers are added, none removed
        c = pmc.census(cfg)          # mfcir's own rule for who is in
        if f < 1:
            ids = [r[0] for r in con.execute("SELECT article_id FROM articles ORDER BY article_id")]; keep = set(random.Random(cfg["seed"]).sample(ids, round(len(ids) * f)))
            with con: con.executemany("DELETE FROM articles WHERE article_id=?", [(i,) for i in ids if i not in keep])
        print("papers to screen:", con.execute("SELECT count(*) FROM articles").fetchone()[0], c); return
    common.frozen(cfg); mf = lambda *x: subprocess.run([sys.executable, "-m", "mfcir", "--data-dir", str(D), "--workers", str(W), *x], cwd=common.HERE.parent / "mfcir_full_v060", check=True)
    if cmd == "after":        # everything after the search is mfcir's own code; only the index inside the sensitivity test is ours
        mf("retractions"); mf("report"); mf("review", "--plan", "--per-file", "250"); import validate_gpu; validate_gpu.run(cfg, *(int(x) for x in sys.argv[3:5])); mf("bundle"); mf("status"); return
    import process_gpu, retrieve_gpu, verify_gpu
    dl = subprocess.Popen([sys.executable, "fetch_many.py", str(D)], cwd=common.HERE, env=dict(os.environ, WORKERS=str(W))) if left(con) else None
    years = [r[0] for r in con.execute("SELECT DISTINCT year FROM articles WHERE year IS NOT NULL ORDER BY 1")]; live = {}; par = int(os.environ.get("YEARS", 3))      # years side by side, each once fully downloaded
    waiting = lambda y: con.execute("SELECT EXISTS(SELECT 1 FROM articles WHERE year=? AND status='pending')", (y,)).fetchone()[0]
    while years or live:
        for y in [y for y, p in live.items() if p.poll() is not None]:
            if live.pop(y).returncode: raise SystemExit(f"processing {y} failed: see logs, then start again")
        if years and len(live) < par and not waiting(years[0]): y = years.pop(0); live[y] = subprocess.Popen([sys.executable, "process_gpu.py", str(D), str(y)], cwd=common.HERE, env=dict(os.environ, WORKERS=str(max(4, W // par)))); continue
        if dl and dl.poll(): raise SystemExit("download stopped early: start this command again to continue")
        if (dl is None or dl.poll() == 0) and years and waiting(years[0]): dl = subprocess.Popen([sys.executable, "fetch_many.py", str(D)], cwd=common.HERE, env=dict(os.environ, WORKERS=str(W)))      # papers added to the list meanwhile
        time.sleep(1)
    if dl and dl.wait(): raise SystemExit("download stopped early: start this command again to continue")
    subprocess.run([sys.executable, "fetch_many.py", str(D)], cwd=common.HERE, check=True, env=dict(os.environ, WORKERS=str(W)))      # one more try for network errors
    process_gpu.run(cfg); T["download+sift"] = time.time() - T0
    if cmd == "load": print("LOADED", round(T["download+sift"])); return
    t = time.time(); retrieve_gpu.run(cfg); T["search"] = time.time() - t; t = time.time(); verify_gpu.run(cfg); T["pairs"] = time.time() - t
    T["total"] = time.time() - T0; T = {k: round(v) for k, v in T.items()}; db.set_meta(con, "full_run_seconds", T)
    print("DONE", json.dumps(T), json.dumps(db.get_meta(con, "verify_stats")), "not downloaded:", con.execute("SELECT count(*) FROM articles WHERE status IN('pending','error')").fetchone()[0])
if __name__ == "__main__": main()
