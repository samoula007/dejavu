"""Stage 1 on the GPU: same decoding, splitting, triage and records as mfcir.process; both SIFT passes done once and kept."""
import common, threading, time, queue, multiprocessing as mp
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2, numpy as np
from mfcir import db, hashing, imgio, panels, process
from mfcir.config import logger
import fastcpu; fastcpu.use()      # same results, less CPU
CH = 1000          # panels per feature file, as mfcir.process.FLUSH


def _work(job):
    fid, path, presplit, cfg = job; cv2.setNumThreads(1)
    try: data = Path(path).read_bytes(); img = imgio.decode(data, cfg["max_megapixels"])
    except (OSError, imgio.ImageError) as e: return fid, None, str(e)[:200], []
    H, W = img.shape[:2]; g0 = imgio.gray(img); out = []
    for i, b in enumerate([(0, 0, W, H)] if presplit else panels.split(g0, cfg["min_side"])):
        c = imgio.crop(img, b); g = np.ascontiguousarray(imgio.gray(c)); r = dict(idx=i, box=b, kind=panels.triage(c, cfg["min_side"]), pixhash=hashing.pixel_hash(g), codes=None, feat=None)
        if r["kind"] == "photo":
            r["codes"] = hashing.codes(g).tobytes(); r["i"] = np.ascontiguousarray(imgio.fit(g, cfg["index_side"], upscale_to=256)[0]); r["w"] = np.ascontiguousarray(imgio.fit(g, cfg["work_side"], upscale_to=300)[0])
        out.append(r)
    return fid, (hashing.file_hash(data), W, H), None, out


def run(cfg, max_year=9999, year=None):
    """year: only that year, with its own range of panel ids and file numbers, so that several years can run side by side and ids still follow time."""
    from glib import Sift
    con, log, t0 = db.connect(cfg), logger(cfg, "process"), time.time(); fdir = Path(cfg["data_dir"]) / "features"; fdir.mkdir(exist_ok=True)
    rows = con.execute("SELECT f.figure_id, f.path, f.article_id, f.source FROM figures f LEFT JOIN articles a USING(article_id) WHERE f.status='pending' AND coalesce(a.year, 0) BETWEEN ? AND ? ORDER BY coalesce(a.year, 0), f.figure_id", (year or 0, year or max_year)).fetchall()
    art = {r["figure_id"]: r["article_id"] for r in rows}; slim = {k: cfg[k] for k in ("index_side", "work_side", "min_side", "max_megapixels")}
    if not rows: return dict(figures=0)
    jobs = [(r["figure_id"], r["path"], r["source"] == "multicare", slim) for r in rows]
    lo_, hi_ = ((year - 2012) * 500_000, (year - 2011) * 500_000) if year else (0, 1 << 40); nxt = max(lo_, con.execute("SELECT coalesce(max(panel_id), 0) FROM panels WHERE panel_id>=? AND panel_id<?", (lo_, hi_)).fetchone()[0]) + 1; nfile = (year - 2012) * 500 if year else len(list(fdir.glob("f_*.npz"))); st = dict(figures=0, panels=0, photo=0, errors=0); clock = dict(wait=0., sift=0., save=0.)
    S = queue.Queue(); [S.put(Sift(cfg.get("sift_pixels", 36e6), 400_000, max(2, cfg["workers"] // 3))) for _ in range(cfg.get("sift_contexts", 2))]; ex, line = ThreadPoolExecutor(S.qsize()), deque(); r_ = cfg["retrieval"]; buf, figs = [], []
    def compute(buf):
        s = S.get(); t = time.time(); ph = [p for p in buf if p["kind"] == "photo"]
        for q, (kp, d) in zip(ph, s.many([p["i"] for p in ph], r_["max_keypoints"], 4, 24, cfg["natural_limit"])):
            if len(d) < cfg["min_natural_keypoints"]: q["kind"], q["codes"] = "no_texture", None; continue
            q["feat"] = (d, (np.floor(kp[:, 3] / (2 * np.pi) * 256).astype(np.int64) % 256).astype(np.uint8), np.clip(np.rint(np.log2(np.maximum(kp[:, 2], .1)) * 8), -127, 127).astype(np.int8))
        ph = [p for p in ph if p["feat"]]; W = s.many([p["w"] for p in ph], cfg["verify"]["max_keypoints"], 0, 32, cfg["natural_limit"]); clock["sift"] += time.time() - t; S.put(s); return ph, W
    def save(buf, figs, ph, W):
        nonlocal nfile
        t = time.time(); name = None
        if ph:
            while (fdir / f"f_{nfile:06d}.npz").exists(): nfile += 1
            name = f"f_{nfile:06d}.npz"; pid = np.array([p["pid"] for p in ph], np.int64); base = str(fdir / f"w_{nfile:06d}"); nfile += 1
            np.save(base + ".desc.npy", np.concatenate([d for _, d in W])); np.save(base + ".kp.npy", np.concatenate([k[:, :2] for k, _ in W])); np.save(base + ".n.npy", np.stack([pid, [len(d) for _, d in W]]))
            tmp = fdir / (name + ".tmp.npz"); np.savez(tmp, pid=pid, n=np.array([len(p["feat"][0]) for p in ph], np.int32), desc=np.concatenate([p["feat"][0] for p in ph]), ang=np.concatenate([p["feat"][1] for p in ph]), lsz=np.concatenate([p["feat"][2] for p in ph])); tmp.rename(fdir / name)
        with con:
            con.executemany("INSERT OR REPLACE INTO panels(panel_id,figure_id,article_id,idx,x,y,w,h,pixhash,codes,kind,n_kp,featfile) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            [(p["pid"], p["fid"], art[p["fid"]], p["idx"], *p["box"], p["pixhash"], p["codes"], p["kind"], len(p["feat"][0]) if p["feat"] else 0, name if p["feat"] else None) for p in buf])
            con.executemany("UPDATE figures SET sha256=?, width=?, height=?, status=?, note=? WHERE figure_id=?", figs)
        clock["save"] += time.time() - t
    def flush(limit=3):
        nonlocal buf, figs
        if buf or figs: line.append((buf, figs, ex.submit(compute, buf))); buf, figs = [], []
        while len(line) > limit or (line and line[0][2].done()): b_, f_, r = line.popleft(); save(b_, f_, *r.result())
    room = threading.Semaphore(4000)      # figures decoded but not yet used: keeps memory flat when the GPU is the slower side
    def feed():
        for j in jobs: room.acquire(); yield j
    with mp.get_context("spawn").Pool(cfg["workers"]) as pool:
        it, t = pool.imap(_work, feed(), chunksize=8), time.time()
        for fid, info, err, pans in it:
            room.release()
            clock["wait"] += time.time() - t; st["figures"] += 1
            if err: st["errors"] += 1; figs.append((None, None, None, "error", err, fid))
            else:
                figs.append((*info, "done", None, fid))
                for p in pans: p.update(pid=nxt, fid=fid); nxt += 1; st["panels"] += 1; st["photo"] += p["kind"] == "photo"; buf.append(p)
            if len(buf) >= CH: flush()
            t = time.time()
        flush(0)
    ex.shutdown(); ctx = [S.get() for _ in range(S.qsize())]
    st.update(seconds=round(time.time() - t0, 1), clock={k: round(v, 1) for k, v in clock.items()}, gpu=[c.times() for c in ctx]); [c.free() for c in ctx]; log.info("process_gpu: %s", st); db.set_meta(con, f"process_stats_{year}" if year else "process_stats", st); return st


if __name__ == "__main__":      # process_gpu.py DIR YEAR
    import os, sys
    from mfcir import config
    c = config.load(data_dir=sys.argv[1]); c["workers"] = int(os.environ.get("WORKERS", 6)); run(c, year=int(sys.argv[2]))
