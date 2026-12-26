import sqlite3, sys
for d in sys.argv[1:]:
    c = sqlite3.connect(d + "/mfcir.sqlite"); q = lambda s: c.execute(s).fetchall()
    print(d, "figures", dict(q("select status,count(*) from figures group by 1")), "panels", q("select count(*),count(distinct figure_id||':'||idx) from panels")[0], "candidates", dict(q("select status,count(*) from candidates group by 1")), "tiers", dict(q("select tier,count(*) from matches group by 1")))
