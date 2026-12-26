"""SQLite store. One file holds all state, so every stage can stop and resume."""
from __future__ import annotations
import json, sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS articles(
  article_id TEXT PRIMARY KEY, pmid TEXT, doi TEXT, title TEXT, journal TEXT, year INTEGER,
  pub_date TEXT, authors TEXT, affiliations TEXT, countries TEXT, license TEXT, abstract TEXT,
  body TEXT, refs TEXT, source TEXT, arm TEXT, is_retracted INTEGER DEFAULT 0,
  n_media INTEGER, status TEXT DEFAULT 'pending', note TEXT, fetched_at TEXT, lang TEXT);
CREATE TABLE IF NOT EXISTS cases(
  case_id TEXT PRIMARY KEY, article_id TEXT, age REAL, sex TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS figures(
  figure_id TEXT PRIMARY KEY, article_id TEXT, case_id TEXT, path TEXT, sha256 TEXT,
  width INTEGER, height INTEGER, label TEXT, caption TEXT, image_type TEXT, source TEXT,
  status TEXT DEFAULT 'pending', note TEXT);
CREATE TABLE IF NOT EXISTS panels(
  panel_id INTEGER PRIMARY KEY, figure_id TEXT, article_id TEXT, idx INTEGER,
  x INTEGER, y INTEGER, w INTEGER, h INTEGER, pixhash TEXT, codes BLOB, kind TEXT,
  n_kp INTEGER, featfile TEXT, UNIQUE(figure_id, idx));
CREATE TABLE IF NOT EXISTS candidates(
  a INTEGER, b INTEGER, exact INTEGER DEFAULT 0, hamming INTEGER, votes INTEGER,
  variant TEXT, status TEXT DEFAULT 'pending', PRIMARY KEY(a, b));
CREATE TABLE IF NOT EXISTS matches(
  a INTEGER, b INTEGER, tier TEXT, inliers INTEGER, ncc REAL, frac REAL, blocks INTEGER,
  overlap_a REAL, overlap_b REAL, mirrored INTEGER, inverted INTEGER, rotation REAL, scale REAL,
  aspect REAL, ssim REAL, local_diff REAL, conflict REAL, transform TEXT, matrix TEXT, config TEXT, PRIMARY KEY(a, b));
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS frame(
  pmcid TEXT PRIMARY KEY, pmid TEXT, doi TEXT, title TEXT, authors TEXT, journal TEXT,
  year INTEGER, pub_date TEXT);
CREATE TABLE IF NOT EXISTS retracted(pmcid TEXT, pmid TEXT, doi TEXT, UNIQUE(pmcid, pmid, doi));
CREATE INDEX IF NOT EXISTS ix_fig_art ON figures(article_id);
CREATE INDEX IF NOT EXISTS ix_pan_art ON panels(article_id);
CREATE INDEX IF NOT EXISTS ix_pan_pix ON panels(pixhash);
DROP INDEX IF EXISTS ix_cand_st;
CREATE INDEX IF NOT EXISTS ix_cand_sab ON candidates(status, a, b);
CREATE INDEX IF NOT EXISTS ix_frame_y ON frame(year);
CREATE INDEX IF NOT EXISTS ix_case_art ON cases(article_id);
"""


def connect(cfg: dict) -> sqlite3.Connection:
    con = sqlite3.connect(Path(cfg["data_dir"]) / "mfcir.sqlite", timeout=60)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(SCHEMA)
    if "conflict" not in {r[1] for r in con.execute("PRAGMA table_info(matches)")}:   # data from 0.3.0
        con.execute("ALTER TABLE matches ADD COLUMN conflict REAL")
    if "lang" not in {r[1] for r in con.execute("PRAGMA table_info(articles)")}:
        con.execute("ALTER TABLE articles ADD COLUMN lang TEXT")
    return con


def upsert(con, table: str, row: dict, key: str) -> None:
    cols = list(row)
    vals = [json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for v in row.values()]
    sets = ",".join(f"{c}=excluded.{c}" for c in cols if c != key)
    con.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))}) "
                f"ON CONFLICT({key}) DO UPDATE SET {sets}", vals)


def set_meta(con, key: str, value) -> None:
    con.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, json.dumps(value)))
    con.commit()


def get_meta(con, key: str, default=None):
    r = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return json.loads(r[0]) if r else default
