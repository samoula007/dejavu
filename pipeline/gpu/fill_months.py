"""fill_months.py DB_DIR OTHER_FRAME_DB OUT : merge two paper lists, then ask again, in 5-day slices, for months where Europe PMC returned fewer papers than it counted"""
import common, sys, json, os, sqlite3, calendar
from concurrent.futures import ThreadPoolExecutor
from mfcir import config, db, net, pmc
con = db.connect(config.load(data_dir=sys.argv[1])); con.execute("ATTACH ? AS o", (sys.argv[2],))
with con: con.execute("INSERT OR IGNORE INTO frame SELECT * FROM o.frame"); con.execute("INSERT OR IGNORE INTO retracted SELECT * FROM o.retracted")
st = {}
for t in ("main", "o"):
    for k, v in con.execute(f"SELECT key,value FROM {t}.meta WHERE key LIKE 'frame:%'"): v = json.loads(v); st[k[6:]] = max(st.get(k[6:], (0, 0)), (v["retrieved"], v["hits"]))
months = [f"{y}-{m:02d}" for y in range(2013, 2027) for m in range(1, 13)]; print("months never listed:", [m for m in months if m not in st]); short = [m for m in months if m in st and st[m][0] < st[m][1]]; print("short months:", {m: st[m][1] - st[m][0] for m in short})
def ask(j):
    m, a, b = j; q = pmc.QUERY.format(a=f"{m}-{a:02d}", b=f"{m}-{b:02d}"); cur, out = "*", []
    while True:
        r = net.get(f"{pmc.EPMC}/search", dict(query=q, format="json", resultType="lite", pageSize=1000, cursorMark=cur)).json(); L = r["resultList"]["result"]; out += L; n = r.get("nextCursorMark")
        if not L or not n or n == cur or len(out) >= r["hitCount"]: return m, r["hitCount"], out
        cur = n
jobs = [(m, d, min(d + 4, calendar.monthrange(int(m[:4]), int(m[5:]))[1])) for m in short for d in (1, 2, 6, 11, 16, 21, 26, 31) if d <= calendar.monthrange(int(m[:4]), int(m[5:]))[1]]; jobs = [(m, a, a if a == 1 else min(b, {2: 5, 6: 10, 11: 15, 16: 20, 21: 25, 26: 30, 31: 31}[a])) for m, a, b in jobs]
before = con.execute("SELECT count(*) FROM frame").fetchone()[0]; hits = got = 0
with ThreadPoolExecutor(12) as ex:
    for m, h, L in ex.map(ask, jobs):
        hits += h; got += len(L)
        with con: con.executemany("INSERT OR IGNORE INTO frame VALUES(?,?,?,?,?,?,?,?)", [(x["pmcid"], x.get("pmid"), (x.get("doi") or "").lower() or None, x.get("title"), x.get("authorString"), x.get("journalTitle"), int(m[:4]), x.get("firstPublicationDate")) for x in L if x.get("pmcid")])
n = con.execute("SELECT count(*) FROM frame").fetchone()[0]; print("slices: counted", hits, "returned", got, "| papers added", n - before, "| total", n, "retracted list", con.execute("SELECT count(*) FROM retracted").fetchone()[0]); print({r[0]: r[1] for r in con.execute("SELECT year,count(*) FROM frame GROUP BY 1")})
os.path.exists(sys.argv[3]) and os.remove(sys.argv[3]); con.execute("ATTACH ? AS f", (sys.argv[3],))
with con: con.execute("CREATE TABLE f.frame AS SELECT * FROM main.frame"); con.execute("CREATE TABLE f.retracted AS SELECT * FROM main.retracted")
print("WRITTEN", sys.argv[3])
