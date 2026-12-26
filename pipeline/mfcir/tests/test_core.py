import cv2
import numpy as np
import pytest
from mfcir import context, features, hashing, imgio, jats, net, panels, report, stats, synth, verify


# ---- decoding
def test_decode_alpha_16bit_and_corrupt():
    g = np.zeros((40, 60, 4), np.uint8)
    assert imgio.decode(cv2.imencode(".png", g)[1].tobytes()).min() == 255           # transparent becomes white
    a = imgio.decode(cv2.imencode(".png", np.linspace(0, 65535, 2400).reshape(40, 60).astype(np.uint16))[1].tobytes())
    assert a.dtype == np.uint8 and a.min() == 0 and a.max() == 255
    with pytest.raises(imgio.ImageError):
        imgio.decode(b"not an image")


# ---- hashing
def test_pixel_hash_same_for_all_eight_orientations(make_scan):
    g = make_scan(1)
    assert len({hashing.pixel_hash(hashing.dihedral(g, k)) for k in range(8)}) == 1
    h = g.copy()
    h[5, 5] ^= 1
    assert hashing.pixel_hash(h) != hashing.pixel_hash(g)


def test_eight_codes_are_found_by_the_right_orientation(make_scan):
    g, c = make_scan(2), None
    c = hashing.codes(g)
    for k in range(8):
        q = hashing.codes(hashing.dihedral(g, k))
        assert np.unpackbits(c ^ q[0], axis=1).sum(1).min() <= 6


# ---- features
@pytest.mark.parametrize("name", ["mirror", "invert", "mirror_invert"])
def test_descriptor_permutation_equals_real_detection(make_scan, name):
    g = make_scan(3)
    t = g[:, ::-1] if "mirror" in name else g
    t = np.ascontiguousarray(255 - t if "invert" in name else t)
    k1, d1 = features.extract(g, 300)
    k2, d2 = features.extract(t, 300)
    x = (g.shape[1] - 1 - k1[:, 0]) if "mirror" in name else k1[:, 0]
    dist = np.hypot(x[:, None] - k2[None, :, 0], k1[:, 1][:, None] - k2[None, :, 1])
    has = dist.min(1) < 1.5
    q = features.variant(d1, name).astype(float)
    nn = ((q[:, None] - d2[None].astype(float)) ** 2).sum(-1).argmin(1)
    ok = dist[np.arange(len(q)), nn] < 3
    assert has.mean() > 0.6 and ok[has].mean() > 0.85
    raw = ((d1[:, None].astype(float) - d2[None]) ** 2).sum(-1).argmin(1)
    assert (dist[np.arange(len(q)), raw] < 3)[has].mean() < 0.3                       # plain SIFT fails here
    da = features.variant_angle(k1[:, 3], name)[ok & has] - k2[nn, 3][ok & has]
    assert np.median(np.abs(np.angle(np.exp(1j * da)))) < 0.1


# ---- panels
def _grid(imgs, r, c, gap, tone):
    h, w = imgs[0].shape
    out = np.full((r * h + (r - 1) * gap, c * w + (c - 1) * gap), tone, np.uint8)
    for i, im in enumerate(imgs):
        y, x = i // c * (h + gap), i % c * (w + gap)
        out[y:y + h, x:x + w] = im
    return out


@pytest.mark.parametrize("r,c,tone", [(1, 2, 255), (2, 2, 255), (2, 3, 0), (3, 1, 255)])
def test_split_grid(make_scan, r, c, tone):
    ims = [np.clip(make_scan(i, 200, 240), 30, 235) for i in range(r * c)]
    g = cv2.imdecode(cv2.imencode(".jpg", _grid(ims, r, c, 8, tone))[1], 0)
    b = panels.split(g)
    assert len(b) == r * c
    assert all(abs(x[2] - 240) <= 8 and abs(x[3] - 200) <= 8 for x in b)


def test_single_scan_is_not_split(make_scan):
    assert len(panels.split(make_scan(5))) == 1


def test_triage(make_scan):
    assert panels.triage(make_scan(6), 96) == "photo"
    chart = np.full((400, 500, 3), 255, np.uint8)
    for i in range(6):
        cv2.rectangle(chart, (50 + 70 * i, 350 - 40 * i), (90 + 70 * i, 380), (180, 90, 20), -1)
        cv2.putText(chart, f"{i * 10}", (50 + 70 * i, 395), 0, 0.5, 0, 1)
    assert panels.triage(chart, 96) == "graphic"
    assert panels.triage(np.full((200, 200), 128, np.uint8), 96) == "blank"
    assert panels.triage(make_scan(6)[:50], 96) == "small"


# ---- verification
@pytest.mark.parametrize("fam", [f for f in synth.FAMILIES if f != "crop to 10% area"])
def test_verify_detects_each_alteration(make_scan, cfg, fam):
    g = make_scan(10, 600, 700)
    q = synth.make(fam, g, 4, [make_scan(i) for i in (21, 22, 23)])
    r = verify.compare(verify.prepare(g, cfg), verify.prepare(q, cfg), cfg)
    assert r["tier"] == "strong", r
    if fam == "horizontal reflection":
        assert r["mirrored"] == 1 and "horizontal reflection" in r["transform"]
    if fam == "vertical reflection":
        assert "vertical reflection" in r["transform"]
    if fam == "rotation 180":
        assert r["mirrored"] == 0 and "rotation 180" in r["transform"]
    if fam == "contrast inversion":
        assert r["inverted"] == 1
    if fam == "re-encoded (JPEG 90)":
        assert r["transform"] == "none detected"


def test_verify_rejects_unrelated_and_shared_annotations(make_scan, cfg):
    a, b = make_scan(30, 600, 700), make_scan(31, 600, 700)
    for im in (a, b):
        for i, t in enumerate(("HOSPITAL 01", "W: 350 L: 40", "SE: 3 IM: 24", "R", "10 cm")):
            cv2.putText(im, t, (10, 30 + 32 * i), 0, 0.9, 255, 2, cv2.LINE_AA)
    assert verify.compare(verify.prepare(a, cfg), verify.prepare(b, cfg), cfg)["tier"] == "reject"


def test_transform_direction(make_scan, cfg):
    g = make_scan(12, 600, 700)
    r = verify.compare(verify.prepare(g, cfg), verify.prepare(np.rot90(g).copy(), cfg), cfg)
    assert abs(abs(r["rotation"]) - 90) < 1 and r["mirrored"] == 0


# ---- text
@pytest.mark.parametrize("t,age,sex", [
    ("A 16-year-old male presented with", 16, "male"), ("We report a 57 year old Caucasian woman", 57, "female"),
    ("An 8-month-old girl", 0.67, "female"), ("a forty-two-year-old man", 42, "male"),
    ("The patient, a male aged 63, was", 63, None), ("A 20\u2010year\u2010old previously healthy female", 20, "female")])
def test_age_sex(t, age, sex):
    p = context.patients(t)
    assert p and abs(p[0]["age"] - age) < 0.01 and p[0]["sex"] == sex


def test_age_ignores_durations():
    assert context.patients("Follow-up at 5 years later was normal. Symptoms for 3 weeks.") == []


def test_links_cite_and_authors():
    a = dict(article_id="PMC1", doi="10.1/x", pub_date="2009-07-30", year=2009, authors=["Nikolaos Eleftheriadis", "C Papaloukas"], refs=[])
    b = dict(article_id="PMC2", doi="10.1/y", pub_date="2010-07-21", year=2010, authors=["Eleftheriadis N"], refs=["10.1/X"])
    L = context.links(b, a)
    assert L["earlier"] == "PMC1" and L["shared_authors"] == ["eleftheriadis n"] and L["later_cites_earlier"] is True


def test_attribution():
    assert context.attribution("CT scan. Reproduced with permission from Smith et al.")
    assert not context.attribution("Axial CT of the abdomen.")


JATS = b"""<article xmlns:xlink="http://www.w3.org/1999/xlink" article-type="case-report"><front><journal-meta><journal-title-group>
<journal-title>J Test</journal-title></journal-title-group></journal-meta><article-meta><article-id pub-id-type="doi">10.1/Z</article-id>
<title-group><article-title>A case</article-title></title-group><contrib-group content-type="author"><contrib><name><surname>Roy</surname>
<given-names>Ann</given-names></name></contrib></contrib-group><aff>Dept, McGill University, Montreal, Canada.</aff>
<pub-date pub-type="epub"><day>3</day><month>2</month><year>2021</year></pub-date><permissions><license><license-p>Creative Commons
Attribution-NonCommercial License</license-p></license></permissions><abstract><p>Text</p></abstract></article-meta></front>
<body><p>Loose first paragraph.</p><sec><title>Case presentation</title><p>A 44-year-old man.</p><fig><label>Fig. 1</label><caption><p>CT.</p></caption>
<graphic xlink:href="f1_HTML.jpg"/></fig></sec></body><back><ref-list><ref><mixed-citation><ext-link ext-link-type="doi" xlink:href="10.1/q"/></mixed-citation></ref></ref-list></back></article>"""


def test_jats():
    x = jats.parse(JATS)
    assert x["authors"] == ["Ann Roy"] and x["countries"] == ["Canada"] and x["license"] == "cc by-nc" and x["refs"] == ["10.1/q"]
    assert x["pub_date"] == "2021-02-03" and x["figures"][0]["files"] == ["f1_HTML.jpg"] and "Loose first" in x["body"]
    assert "44-year-old" in x["case_text"] and "CT." not in x["case_text"]
    assert jats.stem("a/f1_HTML.JPG") == jats.stem("f1_HTML") == "f1_html"


# ---- statistics and categories
def test_wilson_and_kappa():
    lo, hi = stats.wilson(0, 100)
    assert lo == 0 and abs(hi - 0.03699) < 1e-4
    lo, hi = stats.wilson(10, 100)
    assert abs(lo - 0.0552) < 1e-3 and abs(hi - 0.1744) < 1e-3
    a, b = ["y"] * 25 + ["n"] * 25, ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert abs(stats.kappa(a, b) - 0.4) < 1e-9


def test_clusters_count_one_image_once():
    P = [dict(a=1, b=2, art_a="A", art_b="B"), dict(a=2, b=3, art_a="B", art_b="C"), dict(a=7, b=8, art_a="D", art_b="E")]
    c = report.clusters(P, 5)
    assert [x["articles"] for x in c] == [3, 2]


@pytest.mark.parametrize("d,c", [
    (dict(image="different"), "F"), (dict(image="related", patient="incompatible", disclosure="none", discordant=["age", "sex"]), "G"), (dict(image="same", patient="incompatible", disclosure="none", discordant=["age", "sex"]), "E1"),
    (dict(image="same", patient="incompatible", disclosure="cited", discordant=["age"]), "E2"),
    (dict(image="same", patient="incompatible", disclosure="attributed", discordant=["age"]), "A"),
    (dict(image="same", patient="same", disclosure="none"), "C"), (dict(image="same", patient="same", disclosure="cited"), "B"),
    (dict(image="same", patient="unknown", disclosure="none"), "D"), (dict(image="uncertain"), "unresolved image")])
def test_category(d, c):
    assert report.category(d) == c


def test_translation_is_not_reuse():
    art = lambda j, l, au=("Petel D", "Roy A", "Lee B"): dict(journal=j, lang=l, authors=list(au))
    assert context.translation(art("CMAJ", "en"), art("CMAJ", "fr"))
    assert context.translation(art("Enferm Infecc", "en"), art("Enferm Infecc (English Ed.)", "en"))
    assert not context.translation(art("CMAJ", "en"), art("CMAJ", "en"))                          # duplicate publication stays in
    assert not context.translation(art("CMAJ", "en"), art("Cureus", "fr"))                        # another journal stays in
    assert not context.translation(art("CMAJ", "en"), art("CMAJ", "fr", ("Petel D", "Other X")))  # other authors stay in
