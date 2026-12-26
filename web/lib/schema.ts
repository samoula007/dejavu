export const SCHEMA = `
DROP TABLE IF EXISTS matches_fts;
DROP TABLE IF EXISTS match_countries;
DROP TABLE IF EXISTS match_articles;
DROP TABLE IF EXISTS images;
DROP TABLE IF EXISTS facts;
DROP TABLE IF EXISTS matches;
DROP TABLE IF EXISTS articles;
CREATE TABLE articles(id TEXT PRIMARY KEY, title TEXT NOT NULL, journal TEXT NOT NULL, date TEXT NOT NULL, year INTEGER NOT NULL, note TEXT, json TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE matches(
  rid INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, no INTEGER NOT NULL, tier TEXT NOT NULL, status TEXT NOT NULL, note TEXT, part INTEGER NOT NULL, judge TEXT, verdict TEXT, kind TEXT,
  earlier TEXT NOT NULL, later TEXT NOT NULL,
  e_title TEXT NOT NULL, l_title TEXT NOT NULL, e_journal TEXT NOT NULL, l_journal TEXT NOT NULL, e_date TEXT NOT NULL, l_date TEXT NOT NULL, l_year INTEGER NOT NULL,
  e_img TEXT NOT NULL, l_img TEXT NOT NULL, e_ratio REAL NOT NULL, l_ratio REAL NOT NULL,
  months REAL, n_shared INTEGER, keypoints INTEGER NOT NULL,
  cropped INTEGER NOT NULL, rotated INTEGER NOT NULL, mirrored INTEGER NOT NULL, stretched INTEGER NOT NULL, inverted INTEGER NOT NULL, none INTEGER NOT NULL,
  grp INTEGER, grp_articles INTEGER NOT NULL, withheld TEXT, json TEXT NOT NULL);
CREATE INDEX m_points ON matches(keypoints DESC, rid);
CREATE INDEX m_part ON matches(part, keypoints DESC, rid);
CREATE INDEX m_year ON matches(l_year);
CREATE INDEX m_grp ON matches(grp);
CREATE TABLE match_countries(country TEXT NOT NULL, rid INTEGER NOT NULL, PRIMARY KEY(country, rid)) WITHOUT ROWID;
CREATE TABLE match_articles(article TEXT NOT NULL, rid INTEGER NOT NULL, PRIMARY KEY(article, rid)) WITHOUT ROWID;
CREATE TABLE images(key TEXT PRIMARY KEY) WITHOUT ROWID;
CREATE TABLE facts(name TEXT PRIMARY KEY, json TEXT NOT NULL) WITHOUT ROWID;
CREATE VIRTUAL TABLE matches_fts USING fts5(body, content='', tokenize='unicode61 remove_diacritics 2');
`;
