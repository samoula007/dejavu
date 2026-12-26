"""Apply the current rules to pairs that reviewers have already judged, using only the downloaded originals.

Needs no database, and never writes to the earlier pilot's folder. Panels are cut again (the
splitter is deterministic) and each reviewed pair is recognised by its recorded scores.
"""
from __future__ import annotations
import csv, json, multiprocessing as mp, random, sqlite3, statistics, time, zipfile
from collections import Counter
from pathlib import Path
import cv2
import numpy as np
from tqdm import tqdm
from . import __version__, context, features, imgio, jats, panels, process, stats, synth, validate, verify
from .config import fingerprint

SHOWN = ("strong", "review")


def look(pilot: Path) -> dict:
    """What the earlier folder holds. Read-only."""
    d, out = pilot / "data", dict(folder=str(pilot))
    for f in sorted(d.glob("*.sqlite")):
        r = dict(bytes=f.stat().st_size, modified=time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime)))
        try:
            con = sqlite3.connect(f"{f.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
            for t in ("frame", "articles", "panels", "matches"):
                r[t] = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            con.close()
        except sqlite3.Error as e:
            r["error"] = str(e)
        out[f.name] = r
    o = d / "originals"
    out["article_folders"] = sum(x.is_dir() for x in o.iterdir()) if o.is_dir() else 0
    return out


def find(root: Path, fig: str) -> Path | None:
    aid, _, stem = fig.split("_", 2)
    c = [f for f in (root / aid).glob("*") if f.suffix.lower() in imgio.EXTS and jats.stem(f.name)[: len(stem)] == stem
         and (jats.stem(f.name) == stem or len(fig) >= 180)]
    return max(c, key=lambda f: f.stat().st_size) if c else None


def cut(path: Path, cfg) -> list[tuple]:
    img, out = imgio.read(path, cfg["max_megapixels"]), []
    for b in panels.split(imgio.gray(img), cfg["min_side"]):
        c = imgio.crop(img, b)
        if panels.triage(c, cfg["min_side"]) == "photo" and len(process.index_features(np.ascontiguousarray(imgio.gray(c)), cfg)[0]) >= cfg["min_natural_keypoints"]:
            out.append(b)
    return out


def article(root: Path, aid: str) -> dict:
    x = sorted((root / aid).glob("*.xml"))
    return jats.parse(x[-1].read_bytes()) if x else {}


def _judge(job):
    """All panel combinations of two figures; the one whose old scores fit the record is the reviewed pair."""
    r, pa, pb, cfg = job
    verify._init(cfg)
    best = None
    grid = [(a, b) for a in cut(pa, cfg) for b in cut(pb, cfg)]
    for hint in (None, *features.PERM):        # the pilot compared a pair only in the orientation found by the search
        for a, b in grid:
            m = verify.compare(verify._load(str(pa), a), verify._load(str(pb), b), cfg, hint)
            miss = abs(m["ncc"] - float(r["agreement_v03"])) + abs(m["inliers"] - int(r["inliers_v03"])) / 100 + abs(m["blocks"] - int(r["blocks_v03"])) / 100
            if best is None or miss < best[0]:
                best = (miss, m)
        if best and best[0] < 0.01:
            break
    return best


def _altered(job):
    path, seed, cfg = job
    verify._init(cfg)
    out = []
    try:
        box = random.Random(seed).choice(cut(Path(path), cfg) or [None])
        if box is None:
            return out
        g = np.ascontiguousarray(imgio.gray(imgio.crop(imgio.read(path), box)))
        A = verify.prepare(g, cfg)
        for k, f in enumerate(synth.FAMILIES):
            if "montage" in f:
                continue
            m = verify.compare(A, verify.prepare(synth.make(f, g, seed + k), cfg), cfg)
            out.append(dict(source=Path(path).parent.name, family=f, before=m.get("tier_without_conflict", "reject"), now=m["tier"], conflict=m.get("conflict")))
    except (imgio.ImageError, OSError, cv2.error):
        pass
    return out


def run(cfg, pilot, labels=None, sources=200):
    pilot = Path(pilot).expanduser().resolve()
    root = pilot / "data" / "originals"
    out = Path(cfg["data_dir"]) / "recheck"
    out.mkdir(parents=True, exist_ok=True)
    state = look(pilot)
    print(json.dumps(state, indent=1))
    if not state["article_folders"]:
        raise SystemExit(f"No downloaded articles in {root}")
    labels = Path(labels or Path(__file__).parent / "data/pilot2_labels.csv").expanduser()
    if not labels.is_file():
        raise SystemExit(f"Reviewed pairs not found: {labels}. Give the file with --labels.")
    lab = list(csv.DictReader(open(labels, encoding="utf-8")))
    jobs, rows, art = [], [], {}
    A = lambda i: art.setdefault(i, article(root, i))
    for r in lab:
        pa, pb = find(root, r["figure_a"]), find(root, r["figure_b"])
        if pa and pb:
            jobs.append((r, pa, pb, cfg))
        else:
            rows.append(dict(r, status="image file missing"))

    def caption(fig):
        aid, i, _ = fig.split("_", 2)
        return A(aid)["figures"][int(i)]["caption"].strip() if A(aid) else ""
    ctx = mp.get_context("spawn")
    with ctx.Pool(cfg["workers"]) as pool:
        for (r, *_), b in zip(jobs, tqdm(pool.imap(_judge, jobs), total=len(jobs), desc="reviewed pairs", unit="pair")):
            miss, m = b or (9, dict(tier="reject"))
            cap = all(caption(r[k]) for k in ("figure_a", "figure_b"))
            a, c = (dict(article_id=r[k], pub_date=A(r[k]).get("pub_date")) for k in ("article_a", "article_b"))
            rows.append(dict(r, status="ok" if miss < 0.05 else "pair not recognised", tier_now=m["tier"], captioned=int(cap), shown=int(m["tier"] in SHOWN and cap),
                             conflict=m.get("conflict"), agreement=m.get("ncc"), inliers=m.get("inliers"), blocks=m.get("blocks"), mismatch=round(miss, 4),
                             date_a=a["pub_date"], date_b=c["pub_date"], months_apart=context.order(a, c)["months"]))
        # altered copies: development articles only, so that the held-out set stays unused
        dev = sorted(p.name for p in root.iterdir() if p.is_dir() and validate.partition(p.name, cfg["seed"]) == "dev")
        random.Random(cfg["seed"]).shuffle(dev)
        src = []
        for aid in dev:
            if len(src) >= sources:
                break
            f = [x for x in sorted((root / aid).iterdir()) if x.suffix.lower() in imgio.EXTS and x.stat().st_size > 20_000]
            if f:
                src.append((str(random.Random(aid).choice(f)), 1000 * len(src), cfg))
        alt = [x for y in tqdm(pool.imap(_altered, src, chunksize=2), total=len(src), desc="altered copies", unit="image") for x in y]
    keys = list(dict.fromkeys(k for r in rows for k in r))
    _csv(out / "reviewed_pairs.csv", rows, keys)
    _csv(out / "altered_copies.csv", alt, list(alt[0]) if alt else ["source"])

    ok = [r for r in rows if r["status"] == "ok"]
    s = dict(version=__version__, config=fingerprint(cfg), folder=state, status=dict(Counter(r["status"] for r in rows)), verdicts={}, altered={})
    print(f"\n{'Reviewers said':<18}{'Pairs':>6}{'Still shown':>13}{'  as strong':>11}")
    for v in dict.fromkeys(r["label"] for r in lab):
        g = [r for r in ok if r["label"] == v]
        s["verdicts"][v] = dict(pairs=len(g), shown=sum(r["shown"] for r in g), strong=sum(r["shown"] and r["tier_now"] == "strong" for r in g))
        print(f"{v:<18}{len(g):>6}{s['verdicts'][v]['shown']:>13}{s['verdicts'][v]['strong']:>11}")
    was = [x for x in alt if x["before"] == "strong"]
    s["altered"] = dict(tested=len(alt), sources=len({x["source"] for x in alt}), strong_before=len(was), set_aside_now=sum(x["now"] == "layout" for x in was),
                        by_family=dict(Counter(x["family"] for x in was if x["now"] == "layout")))
    if was:
        print(f"\nAltered copies set aside by mistake: {stats.fmt(s['altered']['set_aside_now'], len(was))}")
    if len(ok) < len(rows):
        print(f"Not usable: {len(rows) - len(ok)} of {len(rows)} pairs ({dict(Counter(r['status'] for r in rows if r['status'] != 'ok'))})")
    (out / "summary.json").write_text(json.dumps(s, indent=1))
    z = Path(cfg["data_dir"]).parent / "recheck_upload.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        for p in sorted(out.iterdir()):
            f.write(p, p.name)
    print(f"\nDone. Upload {z}")
    return s


def _csv(path, rows, keys):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
