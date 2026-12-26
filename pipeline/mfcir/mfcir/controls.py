"""Documented real-world image reuse (from retraction notices) as an external sensitivity check.

PMC removes figure files from retracted articles, so most of these images have to be saved by
hand from the publisher's page into data/controls/<control_id>/later/ and .../earlier/.
"""
from __future__ import annotations
import csv, io, zipfile
from pathlib import Path
from . import db, imgio, net, panels, pmc, stats, verify
from .config import logger


def cases():
    return list(csv.DictReader(open(Path(__file__).parent / "data/known_cases.csv", encoding="utf-8")))


def probe(cfg, download=True) -> list[dict]:
    """Report where the images of each documented pair can still be obtained."""
    log, root, out = logger(cfg, "controls"), Path(cfg["data_dir"]) / "controls", []
    for c in cases():
        for side in ("later", "earlier"):
            p, d = c[f"{side}_pmcid"], root / c["control_id"] / side
            d.mkdir(parents=True, exist_ok=True)
            n = sum(f.suffix.lower() in imgio.EXTS for f in d.iterdir())
            src = "already saved" if n else ""
            if not n and p and download:
                try:
                    v = pmc.choose_version(pmc.listing(p))
                    for o in (v[1] if v else []):
                        if Path(o["key"]).suffix.lower() in imgio.EXTS:
                            pmc._get(o, d / Path(o["key"]).name)
                            n += 1
                    src = "PMC bucket" if n else ""
                except Exception as e:
                    log.info("%s %s bucket: %s", c["control_id"], side, e)
                if not n:
                    try:
                        z = net.get(f"{pmc.EPMC}/{p}/supplementaryFiles", dict(includeInlineImage="true"), tries=2).content
                        with zipfile.ZipFile(io.BytesIO(z)) as f:
                            for m in f.namelist():
                                if Path(m).suffix.lower() in imgio.EXTS:
                                    (d / Path(m).name).write_bytes(f.read(m))
                                    n += 1
                        src = "Europe PMC" if n else ""
                    except Exception as e:
                        log.info("%s %s Europe PMC: %s", c["control_id"], side, type(e).__name__)
            out.append(dict(control=c["control_id"], side=side, pmcid=p, doi=c[f"{side}_doi"], images=n,
                            source=src or f"SAVE BY HAND from https://doi.org/{c[f'{side}_doi']} into {d}"))
    with open(root / "availability.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    for r in out:
        log.info("%s %-7s %-12s images=%d %s", r["control"], r["side"], r["pmcid"], r["images"], r["source"])
    return out


def _panels(d, cfg):
    out = []
    for f in sorted(d.glob("*")):
        if f.suffix.lower() in imgio.EXTS:
            try:
                im = imgio.read(f)
            except imgio.ImageError:
                continue
            for i, b in enumerate(panels.split(imgio.gray(im), cfg["min_side"])):
                c = imgio.crop(im, b)
                if panels.triage(c, cfg["min_side"]) in ("photo", "graphic"):
                    out.append((f"{f.name}#{i}", verify.prepare(imgio.gray(c), cfg)))
    return out


def test(cfg) -> list[dict]:
    """Compare every panel of one side with every panel of the other, for each available pair."""
    log, root, out = logger(cfg, "controls"), Path(cfg["data_dir"]) / "controls", []
    for c in cases():
        A, B = _panels(root / c["control_id"] / "later", cfg), _panels(root / c["control_id"] / "earlier", cfg)
        if not A or not B:
            out.append(dict(control=c["control_id"], expected=c["figures"], result="images not available", panels_later=len(A), panels_earlier=len(B), matches=""))
            continue
        hit = []
        for na, a in A:
            for nb, b in B:
                r = verify.compare(a, b, cfg)
                if r["tier"] != "reject":
                    hit.append(f"{na} = {nb} [{r['tier']}, ncc {r['ncc']}, {r['transform']}]")
        out.append(dict(control=c["control_id"], expected=c["figures"], result="DETECTED" if hit else "MISSED",
                        panels_later=len(A), panels_earlier=len(B), matches=" | ".join(hit)))
    with open(root / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    t = [r for r in out if r["result"] != "images not available"]
    log.info("documented controls testable: %d of %d; detected: %s", len(t), len(out), stats.fmt(sum(r["result"] == "DETECTED" for r in t), len(t)))
    for r in out:
        log.info("%s", r)
    return out
