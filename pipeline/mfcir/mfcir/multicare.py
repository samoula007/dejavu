"""Download and ingest MultiCaRe (Zenodo). Version 1 (record 10079370) is the default.

Why version 1: its images are the JPEGs cut at creation, whereas the public loader code for
later versions re-saves every image as WebP with Pillow's default (lossy) settings.
"""
from __future__ import annotations
import ast, json, random, zipfile
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq
from tqdm import tqdm
from . import db, imgio, net
from .config import logger

META = ["metadata.parquet", "cases.parquet", "captions_and_labels.csv", "abstracts.parquet"]


def _dir(cfg, record):
    return Path(cfg["data_dir"]) / "multicare" / str(record)


def fetch(cfg, record="10079370", zips=("PMC2.zip",)):
    log = logger(cfg, "multicare")
    info = net.get(f"https://zenodo.org/api/records/{record}").json()
    files = {f["key"]: f for f in info["files"]}
    d = _dir(cfg, record)
    d.mkdir(parents=True, exist_ok=True)
    (d / "zenodo_record.json").write_text(json.dumps(info, indent=1))
    want = META + (sorted(k for k in files if k.startswith("PMC") and k.endswith(".zip")) if "all" in zips else list(zips))
    miss = [w for w in want if w not in files]
    if miss:
        raise SystemExit(f"Not in Zenodo record {record}: {miss}. Available: {sorted(files)}")
    log.info("MultiCaRe record %s, version %s, licence %s", record, info["metadata"].get("version"),
             (info["metadata"].get("license") or {}).get("id"))
    for w in want:
        f = files[w]
        with tqdm(total=f["size"], desc=w, unit="B", unit_scale=True) as bar:
            net.download(f["links"]["self"], d / w, f["size"], f.get("checksum", "").replace("md5:", "") or None, bar.update)
    return d


def _pick(cols, *names):
    for n in names:
        if n in cols:
            return n
    raise SystemExit(f"MultiCaRe layout changed: none of {names} in columns {list(cols)}. Send this message back for a fix.")


def _nested(path, *names):
    """These parquet files hold one record per article, with a dict or list-of-dicts column."""
    t = pq.read_table(path)
    return t.to_pandas() if not set(names) & set(t.column_names) else t.select([c for c in t.column_names]).to_pandas()


def _sex(s):
    s = str(s or "").lower()
    return "female" if s.startswith("f") else "male" if s.startswith("m") else None


def ingest(cfg, record="10079370", limit_articles=0, seed=None):
    con, log, d = db.connect(cfg), logger(cfg, "multicare"), _dir(cfg, record)
    zips = sorted(d.glob("PMC*.zip"))
    if not zips:
        raise SystemExit("No MultiCaRe image archives found. Run `multicare-fetch` first.")
    members = {}
    for z in zips:
        with zipfile.ZipFile(z) as f:
            for n in f.namelist():
                p = Path(n)
                if p.suffix.lower() in imgio.EXTS and "__MACOSX" not in n:
                    members[p.name] = (z, n)
    cap = pd.read_csv(d / "captions_and_labels.csv", low_memory=False)
    c_file, c_case = _pick(cap.columns, "file"), _pick(cap.columns, "patient_id", "case_id")
    c_main, c_cap = _pick(cap.columns, "main_image"), _pick(cap.columns, "caption")
    c_type = next((c for c in ("image_type", "generic_label") if c in cap.columns), None)
    cap = cap[cap[c_file].isin(members)].copy()
    cap["article"] = cap[c_file].str.split("_").str[0]
    arts = sorted(cap["article"].unique())
    if limit_articles and limit_articles < len(arts):
        arts = sorted(random.Random(cfg["seed"] if seed is None else seed).sample(arts, limit_articles))
    keep = set(arts)
    # documented control articles are always kept
    for r in pd.read_csv(Path(__file__).parent / "data/known_cases.csv").itertuples():
        for p in (r.later_pmcid, r.earlier_pmcid):
            if isinstance(p, str) and p in set(cap["article"]):
                keep.add(p)
                log.info("documented control article %s (%s) IS present in MultiCaRe", p, r.control_id)
    cap = cap[cap["article"].isin(keep)]

    M, meta = pq.read_table(d / "metadata.parquet").to_pandas(), {}
    for x in (M["article_metadata"] if "article_metadata" in M.columns else M.to_dict("records")):
        if x and x.get("pmcid") in keep:
            meta[x["pmcid"]] = x
    abstracts = {}
    if (d / "abstracts.parquet").exists():
        A = pq.read_table(d / "abstracts.parquet").to_pandas()
        ci = next((c for c in ("pmcid", "article_id") if c in A.columns), None)
        if ci and "abstract" in A.columns:
            abstracts = {k: v for k, v in zip(A[ci], A["abstract"]) if k in keep}
    C, cases = pq.read_table(d / "cases.parquet").to_pandas(), []
    if "cases" in C.columns:
        for lst in C["cases"]:
            cases += [c for c in (lst if lst is not None else []) if c["case_id"].split("_")[0] in keep]
    else:
        cases = [c for c in C.to_dict("records") if str(c["case_id"]).split("_")[0] in keep]

    lst = lambda v: [] if v is None else [str(i) for i in v] if not isinstance(v, str) else (
        ast.literal_eval(v) if v.startswith("[") else [s.strip() for s in v.split(",") if s.strip()])
    with con:
        for a in sorted(keep):
            m = meta.get(a, {})
            y = str(m.get("year") or "")
            db.upsert(con, "articles", dict(
                article_id=a, pmid=str(m.get("pmid") or "") or None, doi=(str(m.get("doi") or "").lower().replace("https://doi.org/", "") or None),
                title=m.get("title"), journal=m.get("journal"), year=int(y) if y.isdigit() else None, pub_date=y or None,
                authors=lst(m.get("authors")), license=m.get("license"), abstract=abstracts.get(a), source="multicare",
                arm="multicare", status="ok", n_media=int((cap["article"] == a).sum())), "article_id")
        for c in cases:
            age = c.get("age")
            db.upsert(con, "cases", dict(case_id=c["case_id"], article_id=c["case_id"].split("_")[0],
                                         age=None if age is None or age != age else float(age), sex=_sex(c.get("gender")),
                                         text=c.get("case_text")), "case_id")
    out = d / "images"
    byzip = {}
    for r in cap.itertuples(index=False):
        byzip.setdefault(members[getattr(r, c_file)][0], []).append(r)
    n = 0
    for z, rows in byzip.items():
        with zipfile.ZipFile(z) as f:
            for r in tqdm(rows, desc=f"extract {z.name}", unit="img"):
                name = getattr(r, c_file)
                p = out / name.split("_")[0] / name
                if not p.exists():
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(f.read(members[name][1]))
                text = getattr(r, c_cap)
                con.execute("INSERT OR IGNORE INTO figures(figure_id,article_id,case_id,path,label,caption,image_type,source) "
                            "VALUES(?,?,?,?,?,?,?,'multicare')",
                            (Path(name).stem, r.article, getattr(r, c_case), str(p), getattr(r, c_main),
                             text if isinstance(text, str) else "", str(getattr(r, c_type)) if c_type else None))
                n += 1
        con.commit()
    log.info("MultiCaRe: %d articles, %d cases, %d images registered", len(keep), len(cases), n)
    return dict(articles=len(keep), cases=len(cases), images=n)
