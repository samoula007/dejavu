"""End-to-end tests on generated images and on local stand-ins for the web services."""
import hashlib, io, json, threading, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import cv2
import numpy as np
import pandas as pd
import pytest
from mfcir import db, multicare, net, pmc, process, recheck, report, retrieve, review, synth, validate, verify
from tests.test_core import JATS


def _add(con, d, aid, img, **kw):
    p = d / f"{aid}.jpg"
    cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    with con:
        db.upsert(con, "articles", dict(article_id=aid, title=f"Case {aid} </script><b>x</b>", year=kw.get("year", 2020), source="t", arm="t", status="ok",
                                        authors=kw.get("authors", [])), "article_id")
        db.upsert(con, "cases", dict(case_id=aid + "_1", article_id=aid, age=kw.get("age"), sex=kw.get("sex"), text="text"), "case_id")
        db.upsert(con, "figures", dict(figure_id=aid + "_f", article_id=aid, path=str(p), caption="c", source="pmc"), "figure_id")


@pytest.fixture
def corpus(cfg, tmp_path, make_scan):
    con = db.connect(cfg)
    d = tmp_path / "img"
    d.mkdir()
    for i in range(40):
        _add(con, d, f"PMC{100 + i}", make_scan(100 + i, 480, 560))
    _add(con, d, "PMC900", synth.make("combined + reflection", make_scan(103, 480, 560), 5), year=2024, age=20, sex="female")
    _add(con, d, "PMC901", np.rot90(make_scan(110, 480, 560)).copy(), year=2025)
    white = np.full((480, 8), 255, np.uint8)
    _add(con, d, "PMC902", np.hstack([make_scan(500, 480, 560), white, synth.make("rotation 180", make_scan(120, 480, 560), 1)]), year=2023)
    bad = d / "bad.jpg"
    bad.write_bytes(b"xx")
    with con:
        db.upsert(con, "figures", dict(figure_id="bad", article_id="PMC100", path=str(bad), source="pmc"), "figure_id")
    return cfg, con


PLANTED = {("PMC103", "PMC900"), ("PMC110", "PMC901"), ("PMC120", "PMC902")}


def _strong(con):
    return {tuple(sorted((p["art_a"], p["art_b"]))) for p in report.pairs(con) if p["tier"] == "strong"}


def test_end_to_end(corpus):
    cfg, con = corpus
    s = process.run(cfg)
    assert s["errors"] == 1 and s["photo"] == 44
    retrieve.run(cfg)
    v = verify.run(cfg)
    assert _strong(con) == PLANTED and v["errors"] == 0
    assert process.run(cfg)["figures"] == 0 and verify.run(cfg)["pairs"] == 0          # nothing is redone
    r = report.run(cfg)
    assert r["strong_clusters"] == 3
    files = review.export(cfg)
    html = files[0].read_text()
    assert html.count("</script>") == 1                                                  # article text cannot break out
    pid = [f"{p['a']}-{p['b']}" for p in report.pairs(con)]
    dec = lambda **k: dict(complete=True, image="same", patient="incompatible", disclosure="none", discordant=["age", "sex"], confidence="high", **k)
    for who in ("AA", "BB"):
        D = {x: dec() for x in pid}
        if who == "BB":
            D[pid[0]] = dict(complete=True, image="different")
        Path(cfg["data_dir"], who + ".json").write_text(json.dumps(dict(reviewer=who, file="review_001", decisions=D)))
    a = report.analyse(cfg, [str(Path(cfg["data_dir"], w + ".json")) for w in ("AA", "BB")])
    assert a["disagreements"] == [pid[0]] and a["adjudicated_pairs"] == len(pid) - 1 and a["clusters_with_incompatible_histories"] == 2
    with zipfile.ZipFile(report.bundle(cfg)) as z:
        assert not [n for n in z.namelist() if n.lower().endswith((".jpg", ".png", ".sqlite", ".html"))]


def test_interrupted_processing_resumes(corpus):
    cfg, con = corpus
    process.run(cfg, limit=15)
    n = con.execute("SELECT count(*) FROM figures WHERE status='pending'").fetchone()[0]
    assert n == 44 - 15
    process.run(cfg)
    ids = [r[0] for r in con.execute("SELECT panel_id FROM panels")]
    assert len(ids) == len(set(ids)) == 44
    retrieve.run(cfg)
    verify.run(cfg)
    assert _strong(con) == PLANTED


def test_ivf_shards_give_the_same_matches(corpus):
    cfg, con = corpus
    process.run(cfg)
    cfg["retrieval"].update(exact_below=1000, shard_descriptors=3000)
    import mfcir.process as P
    retrieve.run(cfg)
    verify.run(cfg)
    assert _strong(con) == PLANTED


# ---- PMC bucket stand-in, using the listing format returned by the real bucket in December 2026
def _bucket(store, fail_first):
    class H(BaseHTTPRequestHandler):
        seen = {}

        def log_message(self, *a):
            pass

        def do_GET(self):
            u = urlparse(self.path)
            H.seen[self.path] = H.seen.get(self.path, 0) + 1
            if fail_first and H.seen[self.path] == 1:
                self.send_response(503)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if u.path == "/":
                pre = parse_qs(u.query)["prefix"][0]
                b = "".join(f'<Contents><Key>{k}</Key><ETag>"{hashlib.md5(v).hexdigest()}"</ETag><Size>{len(v)}</Size></Contents>'
                            for k, v in store.items() if k.startswith(pre))
                body = f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><IsTruncated>false</IsTruncated>{b}</ListBucketResult>'.encode()
            else:
                body = store.get(u.path[1:])
            if body is None:
                self.send_response(404)
                self.end_headers()
                return
            st = 200
            if self.headers.get("Range"):
                body, st = body[int(self.headers["Range"].split("=")[1].rstrip("-")):], 206
            self.send_response(st)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def test_fetch_from_bucket(cfg, make_scan, monkeypatch):
    jpg = cv2.imencode(".jpg", make_scan(1))[1].tobytes()
    J = lambda r: json.dumps(dict(pmcid="x", is_retracted=r, license_code="CC BY")).encode()
    store = {"PMC1.1/f1_HTML.webp": jpg, "PMC1.1/f1_HTML.gif": b"tiny", "PMC1.1/PMC1.1.xml": JATS, "PMC1.1/PMC1.1.json": J(False),
             "PMC1.2/PMC1.2.xml": JATS, "PMC1.2/PMC1.2.json": J(False),
             "PMC2.1/PMC2.1.xml": JATS, "PMC2.1/PMC2.1.json": J(True)}
    s = _bucket(store, True)
    monkeypatch.setattr(pmc, "S3", f"http://127.0.0.1:{s.server_port}")
    monkeypatch.setattr(net.time, "sleep", lambda x: None)
    con = db.connect(cfg)
    with con:
        for p in ("PMC1", "PMC2", "PMC3"):
            con.execute("INSERT INTO articles(article_id,source,arm,status,year) VALUES(?,'pmc','random','pending',2021)", (p,))
    st = pmc.fetch(cfg, threads=2)
    assert st == {"ok": 1, "no_images_in_bucket": 1, "not_in_bucket": 1}
    f = con.execute("SELECT * FROM figures").fetchall()
    assert len(f) == 1 and f[0]["path"].endswith("f1_HTML.webp") and Path(f[0]["path"]).read_bytes() == jpg     # largest file, untouched
    assert con.execute("SELECT is_retracted FROM articles WHERE article_id='PMC2'").fetchone()[0] == 1
    assert con.execute("SELECT age, sex FROM cases WHERE article_id='PMC1'").fetchone()[:] == (44.0, "male")


def test_download_resumes_and_checks_md5(tmp_path, monkeypatch):
    data = bytes(range(256)) * 400
    s = _bucket({"x.bin": data}, False)
    d = tmp_path / "x.bin"
    d.with_name("x.bin.part").write_bytes(data[:5000])
    net.download(f"http://127.0.0.1:{s.server_port}/x.bin", d, len(data), hashlib.md5(data).hexdigest())
    assert d.read_bytes() == data
    e = tmp_path / "y.bin"
    e.with_name("y.bin.part").write_bytes(b"\0" * 5000)                                  # damaged partial file
    monkeypatch.setattr(net.time, "sleep", lambda x: None)
    net.download(f"http://127.0.0.1:{s.server_port}/x.bin", e, len(data), hashlib.md5(data).hexdigest())
    assert e.read_bytes() == data


def test_linked_pairs():
    r = [("P1", "Kim A, Roy B, Lee C."), ("P2", "Roy B, Kim A."), ("P3", "Kim A, Zed Q.")]
    assert pmc.linked_pairs(r) == [("P1", "P2")]


def test_multicare_ingest(cfg, make_scan):
    """Layout reproduced from the dataset's own loader (multiversity 2.0.8)."""
    d = multicare._dir(cfg, "10079370")
    d.mkdir(parents=True)
    names = [f"PMC210{i}_f{i}_undivided_1_1.jpg" for i in range(6)]
    with zipfile.ZipFile(d / "PMC2.zip", "w") as z:
        for i, n in enumerate(names):
            z.writestr(f"PMC2/PMC21/{n}", cv2.imencode(".jpg", make_scan(i))[1].tobytes())
    ids = [n.split("_")[0] for n in names]
    pd.DataFrame(dict(file_id=ids, file=names, main_image=names, patient_id=[f"{a}_01" for a in ids], license="CC BY", caption="CT",
                      image_type="radiology")).to_csv(d / "captions_and_labels.csv", index=False)
    pd.DataFrame(dict(article_metadata=[dict(pmcid=a, doi="10.1/a", pmid="1", title="t", year="2010", authors=["A B"], journal="J", license="CC BY")
                                        for a in ids])).to_parquet(d / "metadata.parquet")
    pd.DataFrame(dict(article_id=ids, cases=[[dict(case_id=f"{a}_01", case_text="x", age=40.0, gender="Female")] for a in ids])).to_parquet(d / "cases.parquet")
    r = multicare.ingest(cfg, limit_articles=4)
    assert r == dict(articles=4, cases=4, images=4)
    con = db.connect(cfg)
    c = con.execute("SELECT age, sex FROM cases").fetchone()
    assert (c["age"], c["sex"]) == (40.0, "female")
    assert process.run(cfg)["photo"] == 4


def test_sample_is_drawn_once(cfg):
    con = db.connect(cfg)
    add = lambda a, b: con.executemany("INSERT INTO frame VALUES(?,?,?,?,?,?,?,?)", [(f"PMC{i}", "", "", "", f"Kim {i // 2}, Roy {i // 2}", "", 2020, f"2020-0{1 + i % 2}-01") for i in range(a, b)])
    with con:
        add(0, 60)
    assert pmc.sample(cfg, 10, 8) == {"random": 10, "linked": 8} or pmc.sample(cfg, 10, 8)["linked"] >= 8
    n = con.execute("SELECT count(*) FROM articles").fetchone()[0]
    with con:
        add(60, 90)
    pmc.sample(cfg, 10, 8)
    assert con.execute("SELECT count(*) FROM articles").fetchone()[0] == n


# ---- study design: later article only, fixed look-back, retracted papers left out
def _art(i, d, r=0):
    return dict(article_id=i, pub_date=d, year=int(d[:4] or 0) or None, is_retracted=r, authors="[]", refs="[]")


@pytest.mark.parametrize("d1,d2,r,want", [
    ("2019-01-10", "2023-12-01", 0, "primary"), ("2023-12-01", "2019-01-10", 0, "primary"),
    ("2017-01-10", "2023-12-01", 0, "outside look-back"), ("2014-01-10", "2016-12-01", 0, "later article outside index period"),
    ("2022-05-01", "2022-05-01", 0, "primary"), ("2022", "2022-05-01", 0, "primary"), ("", "2022-05-01", 0, "order unknown"),
    ("2019-01-10", "2023-12-01", 1, "already retracted")])
def test_scope(cfg, d1, d2, r, want):
    assert report.scope(_art("PMC1", d1), _art("PMC2", d2, r), cfg) == want


def test_primary_counts_only_the_later_unretracted_article(corpus):
    cfg, con = corpus
    process.run(cfg)
    retrieve.run(cfg)
    verify.run(cfg)
    with con:
        con.execute("UPDATE articles SET pub_date='2019-06-01', year=2019")
        con.execute("UPDATE articles SET pub_date='2021-06-01', year=2021 WHERE article_id='PMC900'")   # 24 months: primary
        con.execute("UPDATE articles SET pub_date='2023-06-01', year=2023 WHERE article_id='PMC901'")   # 48 months: 60 yes, 36 no
        con.execute("UPDATE articles SET pub_date='2022-06-01', year=2022, is_retracted=1 WHERE article_id='PMC902'")
    assert report.run(cfg)["pairs_by_scope"] == {"primary": 2, "already retracted": 1}
    html = review.export(cfg)[0].read_text()
    assert "PMC900" in html and "PMC901" in html and "PMC902" not in html
    assert "PMC902" in review.export(cfg, everything=True)[0].read_text()
    pid = {p["art_b"]: f"{p['a']}-{p['b']}" for p in report.pairs(con)}
    e = lambda n: dict(complete=True, image="same", patient="incompatible", disclosure="none", discordant=["age", "sex"][:n], confidence="high")
    f = Path(cfg["data_dir"], "c.json")
    f.write_text(json.dumps(dict(reviewer="consensus", file="x", decisions={pid["PMC900"]: e(1), pid["PMC901"]: e(2), pid["PMC902"]: e(2)})))
    x = report.analyse(cfg, [str(f)])["index_articles_by_arm"]["t"]
    assert "1/42 " in x["primary"] and x["sensitivity_36_months"].startswith("0/42 ") and x["sensitivity_E1_or_E2"].startswith("2/42 ")


def test_linked_sample_respects_the_look_back(cfg):
    con = db.connect(cfg)
    rows = [("PMC1", "2013-01-05"), ("PMC2", "2019-01-05"), ("PMC3", "2018-06-05"), ("PMC4", "2020-06-05")]
    with con:
        for i, (p, d) in enumerate(rows):
            con.execute("INSERT INTO frame VALUES(?,?,?,?,?,?,?,?)", (p, "", "", "", ("Kim A, Roy B", "Lee C, Zed Q")[i // 2], "", int(d[:4]), d))
    pmc.sample(cfg, 0, 10)
    assert {r[0] for r in con.execute("SELECT article_id FROM articles")} == {"PMC3", "PMC4"}


# ---- lessons from the first pilot: shared scanner graphics, and the redesigned search
def _console(im, strip=False):
    """Paint the same scanner read-outs, ruler and scale bar on an image."""
    c = np.zeros((480, 130), np.uint8)
    for i, t in enumerate(("0.8 C1-6", "FR   23", "CHI", "Frq 4.0", "Gn   63", "S/A 1/1", "Map F/0", "D  15.0", "DR   72", "AO% 100")):
        cv2.putText(c, t, (6, 24 + 22 * i), 0, 0.5, 190, 1, cv2.LINE_AA)
    for i in range(16):
        cv2.line(c, (60, 260 + 13 * i), (60 + (14 if i % 5 == 0 else 6), 260 + 13 * i), 200, 1)
    return c if strip else np.hstack([im, np.zeros((480, 12), np.uint8), c])


def test_shared_scanner_graphics_do_not_match(cfg, tmp_path, make_scan):
    con = db.connect(cfg)
    d = tmp_path / "img"
    d.mkdir()
    for i in range(12):
        _add(con, d, f"PMC{700 + i}", _console(make_scan(700 + i, 480, 560)))
    _add(con, d, "PMC800", _console(None, strip=True))
    process.run(cfg)
    assert con.execute("SELECT count(*) FROM panels WHERE article_id='PMC800' AND kind='photo'").fetchone()[0] == 0
    retrieve.run(cfg)
    verify.run(cfg)
    assert report.pairs(con) == []
    a, b = (verify.prepare(_console(make_scan(i, 480, 560)), cfg) for i in (1, 2))
    assert verify.compare(a, b, cfg)["tier"] == "reject"


def test_search_compares_only_pairs_the_design_can_use(corpus):
    cfg, con = corpus
    process.run(cfg)
    with con:
        con.execute("UPDATE articles SET pub_date='2019-06-01', year=2019")
        con.execute("UPDATE articles SET pub_date='2021-06-01', year=2021 WHERE article_id='PMC900'")
        con.execute("UPDATE articles SET pub_date='2026-06-01', year=2026 WHERE article_id='PMC901'")     # 84 months later
        con.execute("UPDATE articles SET pub_date='2022-06-01', year=2022, is_retracted=1 WHERE article_id='PMC902'")
    s = retrieve.run(cfg)
    verify.run(cfg)
    assert _strong(con) == {("PMC103", "PMC900")}
    cfg["retrieval"]["restrict_to_design"] = False
    cfg["study"]["exclude_retracted"] = False
    assert retrieve.run(cfg)["index_panels"] >= s["index_panels"]
    verify.run(cfg)
    assert _strong(con) == PLANTED


def test_search_resumes_from_finished_shards(corpus, monkeypatch):
    cfg, con = corpus
    process.run(cfg, limit=20)
    process.run(cfg)
    cfg["retrieval"].update(exact_below=1000, shard_descriptors=3000)
    first = retrieve.run(cfg)
    assert first["shards"] >= 2
    want = [tuple(r) for r in con.execute("SELECT a,b,votes FROM candidates ORDER BY a,b")]
    monkeypatch.setattr(retrieve, "LocalIndex", None)            # would crash if anything were searched again
    retrieve.run(cfg)
    assert [tuple(r) for r in con.execute("SELECT a,b,votes FROM candidates ORDER BY a,b")] == want


# ---- lessons from the second pilot: print-outs that share a layout, and figures that are not clinical
def _printout(bg, seed):
    """One report template (textured background) with patient-specific curves and numbers."""
    r, g = np.random.default_rng(seed), bg.copy()
    h, w = g.shape
    x = np.arange(0, w)
    for k in range(3):                      # readings fill the lower 60%, the shared artwork stays visible above
        y = h * (0.5 + k * 0.17) + 45 * np.interp(x, np.linspace(0, w, 26), r.uniform(-1, 1, 26))
        cv2.polylines(g, [np.column_stack([x, y]).astype(np.int32)], False, 0, 4, cv2.LINE_AA)
    for i in range(14):
        cv2.putText(g, str(r.integers(10, 999)), (int(r.integers(0, w - 70)), int(r.integers(int(0.45 * h), h))), 0, 1, 255, 3, cv2.LINE_AA)
    return g


def test_same_layout_with_other_readings_is_set_aside(cfg, make_scan):
    bg = make_scan(40, 480, 640)
    a, b = (verify.prepare(_printout(bg, i), cfg) for i in (1, 2))
    r = verify.compare(a, b, cfg)
    assert r["tier"] == "layout" and r["conflict"] > cfg["verify"]["max_conflict"]
    same = verify.compare(a, verify.prepare(synth.make("combined republication", _printout(bg, 1), 3), cfg), cfg)   # really the same page
    assert same["tier"] == "strong" and same["conflict"] < cfg["verify"]["max_conflict"]


def test_figures_without_caption_are_left_out(corpus):
    cfg, con = corpus
    process.run(cfg)
    with con:
        con.execute("UPDATE figures SET caption=' ' WHERE article_id='PMC900'")
    retrieve.run(cfg)
    verify.run(cfg)
    assert _strong(con) == PLANTED - {("PMC103", "PMC900")}
    cfg["study"]["require_caption"] = False                       # found again; hidden again by the rule at review
    retrieve.run(cfg)
    verify.run(cfg)
    assert _strong(con) == PLANTED
    cfg["study"]["require_caption"] = True
    assert report.run(cfg)["pairs_by_scope"].get("figure without caption") == 1
    assert "PMC900" not in review.export(cfg)[0].read_text()


def test_old_database_and_unfinished_different_answers(corpus, tmp_path):
    cfg, con = corpus
    process.run(cfg)
    retrieve.run(cfg)
    verify.run(cfg)
    con.execute("ALTER TABLE matches DROP COLUMN conflict")       # a database written by version 0.3.0
    con.commit()
    con = db.connect(cfg)
    n = con.execute("SELECT count(*) FROM matches").fetchone()[0]
    assert verify.run(cfg, again=True)["pairs"] == n and _strong(con) == PLANTED
    p = report.pairs(con)[0]
    f = tmp_path / "d.json"
    f.write_text(json.dumps(dict(reviewer="consensus", file="x", decisions={f"{p['a']}-{p['b']}": dict(image="different", complete=False)})))
    assert report.analyse(cfg, [str(f)])["ppv_strong"].startswith("0/1")


# ---- same-day articles count, once; intervals are reported per article pair
def test_same_day_pair_counts_once_and_gaps_are_reported(corpus):
    cfg, con = corpus
    process.run(cfg)
    retrieve.run(cfg)
    verify.run(cfg)
    with con:
        con.execute("UPDATE articles SET pub_date='2019-06-01', year=2019")
        con.execute("UPDATE articles SET pub_date='2020-06-01', year=2020 WHERE article_id='PMC901'")
    e = dict(complete=True, image="same", patient="incompatible", disclosure="none", discordant=["age", "sex"], confidence="high")
    f = Path(cfg["data_dir"], "c.json")
    f.write_text(json.dumps(dict(reviewer="consensus", file="x", decisions={
        f"{p['a']}-{p['b']}": e for p in report.pairs(con) if p["art_b"] in ("PMC900", "PMC901")})))
    r = report.analyse(cfg, [str(f)])
    assert "2/43 " in r["index_articles_by_arm"]["t"]["primary"]
    g = r["months_between_publications"]["incompatible (E1)"]
    assert g == dict(article_pairs=2, mean=6.0, sd=8.5, median=6.0, range=[0.0, 12.0], same_day=1)


@pytest.mark.parametrize("listed,xml,want", [
    ("2023-01-01", "2023-04-21", "2023-04-21"), ("2023-09-01", "2023-09-05", "2023-09-05"), ("2023-03-02", "2023-04-21", "2023-03-02"),
    ("2023-06-10", "2023-04-21", "2023-04-21"), ("2022-01-01", "2023-04-21", "2022-01-01"), ("2023-01-01", "2023", "2023-01-01")])
def test_placeholder_dates_give_way_to_the_article(cfg, listed, xml, want):
    con = db.connect(cfg)
    with con:
        con.execute("INSERT INTO articles(article_id, year, pub_date) VALUES('PMC1', ?, ?)", (int(listed[:4]), listed))
        x = dict(title="t", abstract="", case_text="", body="", type="case-report", authors=[], affiliations=[], countries=[], license="", refs=[],
                 pub_date=xml, journal="", ids={})
        pmc.store(con, "PMC1", dict(status="ok", version="PMC1.1", x=x, figs=[], missing=0, retracted=False, n_media=0, license=None))
    assert con.execute("SELECT pub_date FROM articles").fetchone()[0] == want


def test_recheck_reads_originals_only(cfg, tmp_path, make_scan, monkeypatch):
    root = tmp_path / "old/data/originals"
    bg = make_scan(40, 480, 640)
    ims = dict(PMC1=make_scan(1, 480, 560), PMC2=synth.make("combined republication", make_scan(1, 480, 560), 5), PMC3=_printout(bg, 1), PMC4=_printout(bg, 2),
               PMC5=make_scan(9, 480, 560), PMC6=make_scan(9, 480, 560))
    for k, im in ims.items():
        (root / k).mkdir(parents=True)
        cv2.imwrite(str(root / k / "gr1.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 92])
        cap = "" if k == "PMC6" else "<caption><p>A scan</p></caption>"
        (root / k / f"{k}.1.xml").write_text(f"""<article article-type="case-report" xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta><pub-date><day>5</day>
          <month>4</month><year>2020</year></pub-date></article-meta></front><body><fig><label>1</label>{cap}<graphic xlink:href="gr1.jpg"/></fig></body></article>""")
    rd = lambda k: verify.prepare(cv2.imread(str(root / k / "gr1.jpg"), 0), cfg)
    lab = []
    for i, (a, b, v) in enumerate((("PMC1", "PMC2", "same clinical"), ("PMC3", "PMC4", "different"), ("PMC5", "PMC6", "author photo"), ("PMC1", "PMC9", "different"))):
        m = verify.compare(rd(a), rd(b), cfg) if b != "PMC9" else dict(ncc=0, inliers=0, blocks=0)
        lab.append(dict(pair=str(i), label=v, tier_v03="strong", article_a=a, article_b=b, figure_a=a + "_0_gr1", figure_b=b + "_0_gr1",
                        agreement_v03=m["ncc"], inliers_v03=m["inliers"], blocks_v03=m["blocks"]))
    pd.DataFrame(lab).to_csv(tmp_path / "l.csv", index=False)
    monkeypatch.setattr(recheck.validate, "partition", lambda a, s: "dev")
    before = sorted((str(p), p.stat().st_mtime_ns) for p in (tmp_path / "old").rglob("*"))
    s = recheck.run(cfg, tmp_path / "old", tmp_path / "l.csv", sources=3)
    assert s["status"] == {"ok": 3, "image file missing": 1}
    assert {k: v["shown"] for k, v in s["verdicts"].items()} == {"same clinical": 1, "different": 0, "author photo": 0}
    assert s["altered"]["tested"] == 60 and s["altered"]["strong_before"] > 40
    assert before == sorted((str(p), p.stat().st_mtime_ns) for p in (tmp_path / "old").rglob("*"))      # nothing written there
    r = pd.read_csv(Path(cfg["data_dir"]) / "recheck/reviewed_pairs.csv")
    assert (r[r.status == "ok"].months_apart == 0).all() and (Path(cfg["data_dir"]).parent / "recheck_upload.zip").exists()


# ---- lessons from the reviewed images of the second pilot
def test_same_template_with_other_colours_is_set_aside(cfg, make_scan):
    """Activity maps: one template brain, patient-specific coloured spots of similar brightness."""
    bg = cv2.cvtColor(make_scan(3, 480, 560), cv2.COLOR_GRAY2BGR)

    def activity(seed):
        r, m = np.random.default_rng(seed), bg.copy()
        for _ in range(14):
            p, c = (int(r.integers(60, 500)), int(r.integers(60, 420))), [(40, 60, 230), (30, 200, 230)][int(r.integers(2))]
            o = np.zeros(bg.shape[:2], np.float32)
            cv2.circle(o, p, int(r.integers(18, 42)), 1, -1)
            o = cv2.GaussianBlur(o, (0, 0), 6)[..., None] * 0.75
            g = cv2.cvtColor(m, cv2.COLOR_BGR2GRAY)[..., None].astype(np.float32)
            t = np.float32(c)[None, None] * g / (0.114 * c[0] + 0.587 * c[1] + 0.299 * c[2])      # same brightness, other colour
            m = np.clip(m * (1 - o) + t * o, 0, 255).astype(np.uint8)
        return m
    a, b = activity(1), activity(2)
    A = verify.prepare(a, cfg)
    r = verify.compare(A, verify.prepare(b, cfg), cfg)
    assert r["tier_without_conflict"] == "strong" and r["tier"] == "layout"
    assert verify.compare(A[:3], verify.prepare(b, cfg)[:3], cfg)["tier"] == "strong"            # invisible without colour
    copy = cv2.imdecode(cv2.imencode(".jpg", cv2.arrowedLine(a[20:460, 25:530].copy(), (80, 80), (150, 140), (0, 0, 255), 4), [1, 60])[1], 1)
    assert verify.compare(A, verify.prepare(copy, cfg), cfg)["tier"] == "strong"
    assert verify.compare(A, verify.prepare(cv2.cvtColor(copy, cv2.COLOR_BGR2GRAY), cfg), cfg)["tier"] == "strong"    # reprinted in grey


def test_few_matching_points_over_a_large_area_are_not_enough(cfg):
    v = cfg["verify"]
    a = dict(ncc=0.85, frac=0.9, blocks=300, conflict=0.1)
    assert verify.tier(30, a, v) == "layout" and verify.tier(90, a, v) == "strong"


def test_fresh_sample_skips_earlier_articles(cfg, tmp_path):
    con = db.connect(cfg)
    with con:
        for i in range(30):
            con.execute("INSERT INTO frame VALUES(?,?,?,?,?,?,?,?)", (f"PMC{i}", "", "", "", "Kim A, Roy B" if i > 25 else "", "", 2020, f"2020-{i % 12 + 1:02d}-10"))
    for i in list(range(10)) + [27]:
        (tmp_path / f"old/data/originals/PMC{i}").mkdir(parents=True)
    pmc.sample(cfg, 100, 10, str(tmp_path / "old"))
    got = {r[0] for r in con.execute("SELECT article_id FROM articles")}
    assert got == {f"PMC{i}" for i in range(10, 30) if i != 27}


def test_validation_with_uncaptioned_figures_in_the_index(corpus, tmp_path, make_scan):
    """Their features are in the index files, but they are no part of the gallery (stopped the third pilot)."""
    cfg, con = corpus
    for i in range(20):
        _add(con, tmp_path / "img", f"PMC{300 + i}", make_scan(300 + i, 480, 560))
    process.run(cfg)
    with con:
        con.execute("UPDATE figures SET caption='' WHERE article_id IN('PMC100','PMC305','PMC319')")
    retrieve.run(cfg)
    verify.run(cfg)
    s = validate.run(cfg, "dev", per_family=2, negatives=30)
    assert s["gallery"] == 61 and s["families"]["ALL"]["strong"] >= 0.8 * s["families"]["ALL"]["n"]
    assert not any(v["strong"] for v in s["negatives"].values())
    report.run(cfg)
    review.export(cfg)
    assert report.bundle(cfg)


def test_full_study_plan_and_article_list(corpus):
    cfg, con = corpus
    with con:
        con.executemany("INSERT INTO frame VALUES(?,?,?,?,?,?,?,?)", [("PMC100", "1", None, "t", "A B", "J", 2020, "2020-02-02"),
                        ("PMC777", "2", None, "t", "A B", "J", 2014, "2014-02-02"), ("PMC778", "3", None, "t", "A B", "J", 2021, "2021-02-02")])
        con.execute("INSERT INTO retracted VALUES('PMC778',NULL,NULL)")
    r = pmc.census(cfg)
    assert con.execute("SELECT arm,status FROM articles WHERE article_id='PMC777'").fetchone()[:] == ("census", "pending")
    assert not con.execute("SELECT 1 FROM articles WHERE article_id='PMC778'").fetchone() and pmc.census(cfg) == r       # fixed once
    process.run(cfg)
    retrieve.run(cfg)
    verify.run(cfg)
    names = [x[0] for x in con.execute("SELECT m.rowid FROM matches m WHERE tier='strong' ORDER BY a")]
    with con:                                       # one strong pair, one weaker pair with a shared author, one without
        con.execute("UPDATE matches SET tier='review' WHERE rowid IN(?,?)", names[1:3])
        p = con.execute("SELECT a.article_id, b.article_id FROM matches m JOIN panels a ON a.panel_id=m.a JOIN panels b ON b.panel_id=m.b WHERE m.rowid=?", (names[1],)).fetchone()
        con.execute("UPDATE articles SET authors='[\"Ann Example\"]' WHERE article_id IN(?,?)", tuple(p))
    review.export(cfg, plan=True, sample=0)
    s = pd.read_csv(Path(cfg["data_dir"], "results/review_selection.csv"))
    assert s.stratum.tolist() == ["strong", "weaker_related"]
    review.export(cfg, plan=True, sample=5)
    assert pd.read_csv(Path(cfg["data_dir"], "results/review_selection.csv")).stratum.tolist() == ["strong", "weaker_related", "weaker_sample"]
