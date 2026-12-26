"""Stage 1: decode figures, hash, split into panels, triage and extract features."""
from __future__ import annotations
import multiprocessing as mp
import time
from pathlib import Path
import cv2
import numpy as np
from tqdm import tqdm
from . import db, features, hashing, imgio, panels
from .config import logger

FLUSH = 1000  # panels per feature file; also the most work lost on interruption


def index_features(g: np.ndarray, cfg: dict):
    r = cfg["retrieval"]
    s, _ = imgio.fit(g, cfg["index_side"], upscale_to=256)
    kp, d = features.extract(s, r["max_keypoints"], balance=4, block=24, limit=cfg["natural_limit"])
    ang = np.floor(kp[:, 3] / (2 * np.pi) * 256).astype(np.int64) % 256
    lsz = np.clip(np.rint(np.log2(np.maximum(kp[:, 2], 0.1)) * 8), -127, 127)
    return d, ang.astype(np.uint8), lsz.astype(np.int8)


def _work(job):
    fid, path, presplit, cfg = job
    cv2.setNumThreads(1)
    try:
        data = Path(path).read_bytes()
        img = imgio.decode(data, cfg["max_megapixels"])
    except (OSError, imgio.ImageError) as e:
        return fid, None, str(e)[:200], []
    H, W = img.shape[:2]
    g0 = imgio.gray(img)
    boxes = [(0, 0, W, H)] if presplit else panels.split(g0, cfg["min_side"])
    out = []
    for i, b in enumerate(boxes):
        c = imgio.crop(img, b)
        g = np.ascontiguousarray(imgio.gray(c))
        kind = panels.triage(c, cfg["min_side"])
        rec = dict(idx=i, box=b, kind=kind, pixhash=hashing.pixel_hash(g), codes=None, feat=None)
        if kind == "photo":
            f = index_features(g, cfg)
            if len(f[0]) < cfg["min_natural_keypoints"]:
                rec["kind"] = "no_texture"      # tables, rulers, scanner side bars, ECG strips, near-empty panels
            else:
                rec["codes"], rec["feat"] = hashing.codes(g).tobytes(), f
        out.append(rec)
    return fid, (hashing.file_hash(data), W, H), None, out


def run(cfg: dict, limit: int = 0) -> dict:
    con, log = db.connect(cfg), logger(cfg, "process")
    fdir = Path(cfg["data_dir"]) / "features"
    fdir.mkdir(exist_ok=True)
    # by publication year, so that feature files cover narrow date ranges (retrieval skips the rest)
    rows = con.execute("SELECT f.figure_id, f.path, f.article_id, f.source FROM figures f LEFT JOIN articles a USING(article_id) "
                       "WHERE f.status='pending' ORDER BY coalesce(a.year, 0), f.figure_id" + (f" LIMIT {int(limit)}" if limit else "")).fetchall()
    log.info("process: %d figures pending, %d workers", len(rows), cfg["workers"])
    art = {r["figure_id"]: r["article_id"] for r in rows}
    slim = {k: cfg[k] for k in ("index_side", "min_side", "max_megapixels", "retrieval", "natural_limit", "min_natural_keypoints")}
    jobs = [(r["figure_id"], r["path"], r["source"] == "multicare", slim) for r in rows]
    nxt = (con.execute("SELECT max(panel_id) FROM panels").fetchone()[0] or 0) + 1
    nfile = len(list(fdir.glob("f_*.npz")))
    buf, figs, stats, t0 = [], [], dict(figures=0, panels=0, photo=0, errors=0), time.time()

    def flush():
        nonlocal nfile, buf, figs
        ph = [p for p in buf if p["feat"] is not None]
        name = None
        if ph:
            while True:
                name = f"f_{nfile:06d}.npz"
                nfile += 1
                if not (fdir / name).exists():
                    break
            tmp = fdir / (name + ".tmp.npz")
            np.savez(tmp, pid=np.array([p["pid"] for p in ph], np.int64),
                     n=np.array([len(p["feat"][0]) for p in ph], np.int32),
                     desc=np.concatenate([p["feat"][0] for p in ph]),
                     ang=np.concatenate([p["feat"][1] for p in ph]),
                     lsz=np.concatenate([p["feat"][2] for p in ph]))
            tmp.rename(fdir / name)
        with con:
            con.executemany("INSERT OR REPLACE INTO panels(panel_id,figure_id,article_id,idx,x,y,w,h,pixhash,"
                            "codes,kind,n_kp,featfile) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            [(p["pid"], p["fid"], art[p["fid"]], p["idx"], *p["box"], p["pixhash"], p["codes"],
                              p["kind"], len(p["feat"][0]) if p["feat"] else 0, name if p["feat"] else None)
                             for p in buf])
            con.executemany("UPDATE figures SET sha256=?, width=?, height=?, status=?, note=? WHERE figure_id=?", figs)
        buf, figs = [], []

    ctx = mp.get_context("spawn")
    pool = ctx.Pool(cfg["workers"]) if cfg["workers"] > 1 and len(jobs) > 50 else None
    it = pool.imap(_work, jobs, chunksize=8) if pool else map(_work, jobs)
    try:
        for fid, info, err, pans in tqdm(it, total=len(jobs), desc="process", unit="fig"):
            stats["figures"] += 1
            if err:
                stats["errors"] += 1
                figs.append((None, None, None, "error", err, fid))
            else:
                figs.append((*info, "done", None, fid))
                for p in pans:
                    p.update(pid=nxt, fid=fid)
                    nxt += 1
                    stats["panels"] += 1
                    stats["photo"] += p["kind"] == "photo"
                    buf.append(p)
            if len(buf) >= FLUSH:
                flush()
        flush()
    finally:
        if pool:
            pool.terminate()
            pool.join()
    stats["seconds"] = round(time.time() - t0, 1)
    log.info("process: %s", stats)
    if rows:
        db.set_meta(con, "process_stats", stats)
    return stats
