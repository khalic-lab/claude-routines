"""The lane's state: one SQLite file on this Mac (stdlib sqlite3, no server).

    feeds      per feed: validators for a conditional GET, back-off, last good read
    seen       every GUID and URL a feed has shown; an item is judged only on first sight
    items      one row per item, with its verdict and the stage that gave it
    item_keys  identity keys of an item (URL, arXiv id, DOI, title), for the mechanical stage
    vectors    embeddings of items ("i:<id>") and of published stories ("s:<story id>")
    decisions  every pair the model judged
    trouble    what is wrong now, and since when (lane_health.py)
    spend      calls to the hosted models and their cost, per UTC day

Nothing here is needed to publish a brief. Deleting the file costs one cold start: the next tick
stores what the feeds show now as history.
"""
import datetime as dt
import os
import sqlite3

DEFAULT_DB = os.path.expanduser("~/Library/Application Support/claude-routines/lane.db")
KEEP_DAYS = 60       # items, decisions, and seen keys no feed has shown for that long
HISTORY_DAYS = 30    # how far back an item is compared

# items.status
PENDING = "pending"          # stored, not settled yet
STALE = "stale"              # already old when first seen: history to compare with, never news
SAME = "same"
DEVELOPMENT = "development"
NEW = "new"

VECTORS = """
CREATE TABLE IF NOT EXISTS vectors (
  ref TEXT NOT NULL, model TEXT NOT NULL, text_hash TEXT NOT NULL, day TEXT NOT NULL,
  vec BLOB NOT NULL, PRIMARY KEY (ref, model));
"""
SCHEMA = VECTORS + """
CREATE TABLE IF NOT EXISTS feeds (
  name TEXT PRIMARY KEY, url TEXT, etag TEXT, last_modified TEXT, last_status TEXT,
  last_ok TEXT, fails INTEGER NOT NULL DEFAULT 0, backoff_until TEXT);
CREATE TABLE IF NOT EXISTS seen (
  key TEXT NOT NULL, feed TEXT NOT NULL, last_seen TEXT NOT NULL, PRIMARY KEY (key, feed));
CREATE INDEX IF NOT EXISTS seen_feed ON seen(feed);
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY, feed TEXT NOT NULL, domain TEXT, title TEXT NOT NULL, url TEXT,
  summary TEXT, published TEXT, first_seen TEXT NOT NULL, at TEXT NOT NULL,
  status TEXT NOT NULL, stage TEXT, match TEXT, score REAL, unjudged INTEGER NOT NULL DEFAULT 0,
  note TEXT, settled_at TEXT, topics TEXT);
CREATE INDEX IF NOT EXISTS items_at ON items(at);
CREATE INDEX IF NOT EXISTS items_status ON items(status);
CREATE TABLE IF NOT EXISTS item_keys (
  key TEXT NOT NULL, item INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  PRIMARY KEY (key, item));
CREATE TABLE IF NOT EXISTS decisions (
  id INTEGER PRIMARY KEY, item INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  other TEXT NOT NULL, score REAL, label TEXT, model TEXT, secs REAL, at TEXT NOT NULL, note TEXT);
CREATE INDEX IF NOT EXISTS decisions_item ON decisions(item);
CREATE TABLE IF NOT EXISTS trouble (kind TEXT PRIMARY KEY, since TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS spend (day TEXT PRIMARY KEY, calls INTEGER NOT NULL, usd REAL NOT NULL);
"""


def iso(d):
    """Aware datetime -> the one timestamp form stored here (UTC, seconds, sorts as text)."""
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc) if s else None


def connect(path):
    if path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    if sum(r["pk"] > 0 for r in conn.execute("PRAGMA table_info(vectors)")) == 1:
        # A file from before 2026-12-29 held one model's vector per text; the two engines need one each.
        conn.executescript("BEGIN; ALTER TABLE vectors RENAME TO vectors_old;" + VECTORS +
                           "INSERT INTO vectors SELECT ref, model, text_hash, day, vec FROM vectors_old;"
                           "DROP TABLE vectors_old; COMMIT;")
    if "topics" not in [r["name"] for r in conn.execute("PRAGMA table_info(items)")]:
        conn.execute("ALTER TABLE items ADD COLUMN topics TEXT")    # a file from before 2026-12-29
    return conn


def settle(conn, item_id, status, stage, now, match=None, score=None, unjudged=False, note=None):
    conn.execute("UPDATE items SET status=?, stage=?, match=?, score=?, unjudged=?, note=?, settled_at=?"
                 " WHERE id=?", (status, stage, match, score, int(unjudged), note, iso(now), item_id))


def prune(conn, now, keep_days=KEEP_DAYS):
    """Forget what is past the window. A seen key goes by when a feed LAST showed it, so an old
    item that sits in a slow feed for a year is not news again after 60 days."""
    cut = iso(now - dt.timedelta(days=keep_days))
    # A vector goes with its item. A published story's vector goes by its day.
    conn.execute("DELETE FROM vectors WHERE ref IN (SELECT 'i:' || id FROM items WHERE first_seen < ?)", (cut,))
    conn.execute("DELETE FROM vectors WHERE ref LIKE 's:%' AND day < ?", (cut[:10],))
    conn.execute("DELETE FROM items WHERE first_seen < ?", (cut,))
    conn.execute("DELETE FROM seen WHERE last_seen < ?", (cut,))
