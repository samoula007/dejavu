"""Command line entry point: python -m mfcir <command>."""
from __future__ import annotations
import argparse, shutil, sys
from . import __version__, config, db


def doctor(cfg):
    """Check the environment before anything is downloaded."""
    import cv2, faiss, numpy as np, platform
    from . import features, net, pmc
    ok = True
    print(f"mfcir {__version__}  Python {platform.python_version()}  {platform.platform()}")
    print(f"opencv {cv2.__version__}  faiss {faiss.__version__}  numpy {np.__version__}  workers {cfg['workers']}")
    print(f"data folder {cfg['data_dir']}  free disk {shutil.disk_usage(cfg['data_dir']).free / 1e9:.0f} GB")
    g = cv2.GaussianBlur(np.random.default_rng(0).integers(0, 255, (300, 300), np.uint8), (0, 0), 3)
    print("feature extraction:", "ok" if len(features.extract(cv2.normalize(g, None, 0, 255, cv2.NORM_MINMAX), 100)[0]) else "FAILED")
    for name, f in (("Zenodo", lambda: net.get("https://zenodo.org/api/records/10079370", tries=2)),
                    ("Europe PMC", lambda: net.get(f"{pmc.EPMC}/search", dict(query="test", format="json", pageSize=1), tries=2)),
                    ("PMC bucket", lambda: pmc.listing("PMC13821948") or 1 / 0)):
        try:
            f()
            print(f"{name}: reachable")
        except Exception as e:
            ok = ok and name == "Zenodo"      # only MultiCaRe needs it
            print(f"{name}: NOT reachable ({type(e).__name__}: {e})")
    return ok


def main(argv=None):
    p = argparse.ArgumentParser(prog="mfcir", description="MedForensics clinical image reuse pilot")
    p.add_argument("--config")
    p.add_argument("--data-dir")
    p.add_argument("--workers", type=int)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("doctor", help="check the environment and network")
    x = s.add_parser("multicare-fetch", help="download MultiCaRe metadata and image archives")
    x.add_argument("--record", default="10079370")
    x.add_argument("--zips", nargs="+", default=["PMC2.zip"], help="archive names, or 'all'")
    x = s.add_parser("multicare-ingest")
    x.add_argument("--record", default="10079370")
    x.add_argument("--articles", type=int, default=0, help="random subset of articles (0 = all)")
    x = s.add_parser("frame", help="enumerate open-access case reports by month")
    x.add_argument("--start", help="default: index start minus the look-back")
    x.add_argument("--end", help="default: index end")
    s.add_parser("retractions", help="refresh the list of retracted case reports")
    x = s.add_parser("sample")
    x.add_argument("--per-year", type=int, default=500)
    x.add_argument("--linked", type=int, default=5000)
    x.add_argument("--exclude", help="folder of an earlier pilot whose articles must not be drawn again")
    s.add_parser("census", help="full study: take every listed article")
    x = s.add_parser("fetch", help="download sampled articles from the PMC bucket")
    x.add_argument("--threads", type=int, default=6)
    x.add_argument("--limit", type=int, default=0)
    x = s.add_parser("process")
    x.add_argument("--limit", type=int, default=0)
    s.add_parser("retrieve")
    x = s.add_parser("verify")
    x.add_argument("--again", action="store_true", help="compare all candidates again under the current rules")
    x = s.add_parser("recheck", help="how the current rules treat pairs that were already reviewed")
    x.add_argument("pilot", help="folder of the earlier pilot; it is only read")
    x.add_argument("--labels", help="CSV with the reviewed pairs (default: pilot 2)")
    x.add_argument("--sources", type=int, default=200, help="images used for the altered-copy test")
    x = s.add_parser("validate")
    x.add_argument("--split", choices=["dev", "test"], default="dev")
    x.add_argument("--per-family", type=int, default=50)
    x.add_argument("--negatives", type=int, default=1000)
    x = s.add_parser("controls", help="documented real-world reuse")
    x.add_argument("--test", action="store_true", help="compare the saved images")
    x = s.add_parser("review", help="write the HTML review files")
    x.add_argument("--per-file", type=int, default=100)
    x.add_argument("--everything", action="store_true", help="include pairs outside the study design")
    x.add_argument("--limit", type=int, default=0)
    x.add_argument("--audit", type=int, default=0, help="add this many random pairs from those set aside as shared layouts")
    x.add_argument("--plan", action="store_true", help="the review plan of the full study")
    s.add_parser("report")
    x = s.add_parser("analyse", help="agreement and adjudicated results from exported decisions")
    x.add_argument("files", nargs="+")
    s.add_parser("bundle", help="zip the results for upload (no images, no article text)")
    s.add_parser("status")
    a = p.parse_args(argv)
    cfg = config.load(a.config, a.data_dir)
    if a.workers:
        cfg["workers"] = a.workers
    if a.cmd == "doctor":
        sys.exit(0 if doctor(cfg) else 1)
    elif a.cmd == "multicare-fetch":
        from . import multicare
        multicare.fetch(cfg, a.record, a.zips)
    elif a.cmd == "multicare-ingest":
        from . import multicare
        multicare.ingest(cfg, a.record, a.articles)
    elif a.cmd in ("frame", "sample", "census", "fetch", "retractions"):
        from . import pmc
        st = cfg["study"]
        n = int(st["index_start"][:4]) * 12 + int(st["index_start"][5:7]) - 1 - st["lookback_months"]
        first = f"{n // 12}-{n % 12 + 1:02d}"
        {"frame": lambda: pmc.frame(cfg, a.start or first, a.end or st["index_end"]), "sample": lambda: pmc.sample(cfg, a.per_year, a.linked, a.exclude),
         "fetch": lambda: pmc.fetch(cfg, a.threads, a.limit), "retractions": lambda: pmc.retractions(cfg), "census": lambda: pmc.census(cfg)}[a.cmd]()
    elif a.cmd == "process":
        from . import process
        process.run(cfg, a.limit)
    elif a.cmd == "retrieve":
        from . import retrieve
        retrieve.run(cfg)
    elif a.cmd == "verify":
        from . import verify
        verify.run(cfg, a.again)
    elif a.cmd == "recheck":
        from . import recheck
        recheck.run(cfg, a.pilot, a.labels, a.sources)
    elif a.cmd == "validate":
        from . import validate
        print(validate.table(validate.run(cfg, a.split, a.per_family, a.negatives)))
    elif a.cmd == "controls":
        from . import controls
        controls.test(cfg) if a.test else controls.probe(cfg)
    elif a.cmd == "review":
        from . import review
        for f in review.export(cfg, a.per_file, limit=a.limit, everything=a.everything, audit=a.audit, plan=a.plan):
            print(f)
    elif a.cmd == "report":
        from . import report
        report.run(cfg)
    elif a.cmd == "analyse":
        from . import report
        report.analyse(cfg, a.files)
    elif a.cmd == "bundle":
        from . import report
        print(report.bundle(cfg))
    elif a.cmd == "status":
        con = db.connect(cfg)
        for t, c in (("articles", "status"), ("figures", "status"), ("panels", "kind"), ("candidates", "status"), ("matches", "tier")):
            print(f"{t:<11}", dict(con.execute(f"SELECT {c}, count(*) FROM {t} GROUP BY 1").fetchall()))
