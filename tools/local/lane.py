#!/usr/bin/env python3
"""The local lane: poll RSS feeds on the Mac and settle, for each new item, whether it is news.

    lane.py tick       one pass: poll, then mechanical checks, embeddings, model (in that order)
    lane.py status     what the state file holds

An item reaches a stage only when the one before could not settle it. Verdicts: `stale` (old when
first seen), `same` (already reported), `development` (a further step in a known story), `new`.
Anything a stage cannot settle counts as new and is marked unjudged: the lane never drops an item
silently. Shadow mode: it writes its own state file and a log line, nothing in the repository.

Design and contracts: docs/PLAN-2026-12-28-local-first-phases.md.
"""
import argparse
import concurrent.futures
import datetime as dt
import fcntl
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_HERE))
for _p in (_HERE, os.path.dirname(_HERE), os.path.join(_REPO, "tools", "dedup"),
           os.path.join(_REPO, "tools", "sources")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import dedup  # noqa: E402
import feeds as feedreader  # noqa: E402
import mech  # noqa: E402
import registry  # noqa: E402
import state  # noqa: E402

USER_AGENT = "rss-lane/1.0 (feed reader)"
WINDOW_HOURS = 48
HOSTS_AT_ONCE = 8
FETCH_TIMEOUT = 25
BACKOFF = dt.timedelta(hours=6)
PACE_SECONDS = {"export.arxiv.org": 4}   # same pace as tools/fetch.py
# The owner's shell points these at a bundle curl rejects, and then every HTTPS request fails.
_CA_VARS = ("CURL_CA_BUNDLE", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE")


def clean_env():
    return {k: v for k, v in os.environ.items() if k not in _CA_VARS}


def log(msg):
    print(msg, flush=True)


# --- feeds ---------------------------------------------------------------------------------

def load_feeds(path, langs=("en",)):
    """{name: entry} for the feeds the lane polls."""
    with open(path, encoding="utf-8") as fh:
        table = registry.yaml_load(fh.read())["feeds"]
    return {n: f for n, f in table.items() if f.get("enabled", True) and f.get("lang") in langs}


def _last_headers(raw):
    """Header names (lower case) of the final response; curl -L writes one block per hop."""
    blocks = [b for b in re.split(r"\r?\n\r?\n", raw) if b.strip()]
    out = {}
    for line in (blocks[-1].splitlines()[1:] if blocks else []):
        name, sep, value = line.partition(":")
        if sep:
            out[name.strip().lower()] = value.strip()
    return out


def fetch_feed(url, prior, timeout=FETCH_TIMEOUT):
    """One conditional GET. Returns {status, etag, last_modified, entries, error}: status is the
    HTTP code as text ("000" when there was no answer), entries is None unless it was a 200."""
    with tempfile.TemporaryDirectory(prefix="lane-") as tmp:
        body, head = os.path.join(tmp, "body"), os.path.join(tmp, "head")
        cmd = ["curl", "-gsSL", "--compressed", "--max-time", str(timeout), "-A", USER_AGENT,
               "-D", head, "-o", body, "-w", "%{http_code}"]
        if prior.get("etag"):
            cmd += ["-H", "If-None-Match: " + prior["etag"]]
        if prior.get("last_modified"):
            cmd += ["-H", "If-Modified-Since: " + prior["last_modified"]]
        run = subprocess.run(cmd + ["--", url], capture_output=True, text=True, env=clean_env())
        out = {"status": run.stdout.strip() or "000", "etag": None, "last_modified": None,
               "entries": None, "error": None}
        if out["status"] == "304":
            return out
        if out["status"] != "200":
            out["error"] = (run.stderr.strip().splitlines() or ["HTTP " + out["status"]])[0][:160]
            return out
        with open(head, encoding="latin-1") as fh:
            headers = _last_headers(fh.read())
        out["etag"], out["last_modified"] = headers.get("etag"), headers.get("last-modified")
        try:
            out["entries"] = feedreader.read_entries(body)
        except (OSError, ValueError) as exc:
            out["error"] = str(exc)[:160]
        return out


def poll(conn, feeds, now, fetch=fetch_feed, sleep=time.sleep):
    """Fetch every feed that is due, at most HOSTS_AT_ONCE hosts at a time and one request per
    host at a time. Returns ([(name, entry, first_poll)], counts)."""
    rows = {r["name"]: dict(r) for r in conn.execute("SELECT * FROM feeds")}
    due, waiting = {}, 0
    for name, feed in feeds.items():
        prior = rows.get(name) or {}
        if prior.get("url") != feed["url"]:
            prior = {}                      # a changed address has no validators and no back-off
        if prior.get("backoff_until") and state.parse(prior["backoff_until"]) > now:
            waiting += 1
            continue
        due.setdefault(urllib.parse.urlsplit(feed["url"]).netloc.lower(), []).append((name, feed, prior))

    def one_host(job):
        host, group = job
        out = []
        for n, (name, feed, prior) in enumerate(group):
            if n and host in PACE_SECONDS:
                sleep(PACE_SECONDS[host])
            out.append((name, feed, prior, fetch(feed["url"], prior)))
        return out

    entries, counts = [], {"ok": 0, "unchanged": 0, "failed": 0, "waiting": waiting}
    stamp = state.iso(now)
    with concurrent.futures.ThreadPoolExecutor(HOSTS_AT_ONCE) as pool:
        results = [r for group in pool.map(one_host, sorted(due.items())) for r in group]
    for name, feed, prior, res in results:
        good = res["status"] == "304" or res["entries"] is not None
        if res["status"] == "304":
            counts["unchanged"] += 1
            conn.execute("UPDATE seen SET last_seen=? WHERE feed=?", (stamp, name))
        elif good:
            counts["ok"] += 1
            entries += [(name, e, not prior.get("first_ok")) for e in res["entries"]]
        else:
            counts["failed"] += 1
            log("  feed %s: %s %s" % (name, res["status"], res["error"] or ""))
        keep = prior if res["status"] == "304" or not good else res
        # A refusal (4xx, 5xx) is left alone for six hours. No answer at all is retried next tick.
        backoff = state.iso(now + BACKOFF) if not good and res["status"][:1] in "45" else None
        conn.execute(
            "INSERT OR REPLACE INTO feeds (name, url, etag, last_modified, last_status, first_ok,"
            " last_ok, fails, backoff_until) VALUES (?,?,?,?,?,?,?,?,?)",
            (name, feed["url"], keep.get("etag"), keep.get("last_modified"), res["status"],
             prior.get("first_ok") or (stamp if good else None),
             stamp if good else prior.get("last_ok"),
             0 if good else (prior.get("fails") or 0) + 1, backoff))
    return entries, counts


# --- stage 1 -------------------------------------------------------------------------------

def ingest(conn, feeds, entries, now):
    """Store each entry no feed has shown before; return the ids still open, oldest first."""
    stamp, fresh = state.iso(now), []
    for name, e, first_poll in entries:
        host = urllib.parse.urlsplit(feeds[name]["url"]).netloc.lower()
        keys = mech.seen_keys(e, host)
        marks = ",".join("?" * len(keys))
        known = conn.execute("SELECT 1 FROM seen WHERE key IN (%s) LIMIT 1" % marks, keys).fetchone()
        conn.executemany("INSERT OR REPLACE INTO seen (key, feed, last_seen) VALUES (?,?,?)",
                         [(k, name, stamp) for k in keys])
        if not known and e["title"]:
            fresh.append((min(e["date"] or now, now), name, e, first_poll))
    open_ids = []
    for at, name, e, first_poll in sorted(fresh, key=lambda f: f[0]):
        window = dt.timedelta(hours=feeds[name].get("window_hours") or WINDOW_HOURS)
        note = None
        if now - at > window:
            note = "older than %d h" % (window.total_seconds() // 3600)
        elif not e["date"] and first_poll:
            note = "undated, on the feed's first poll"
        elif mech.is_replacement(e):
            note = "new version of an old paper"
        item = conn.execute(
            "INSERT INTO items (feed, domain, title, url, summary, published, first_seen, at, status,"
            " stage, note, settled_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (name, feeds[name].get("domain"), e["title"], e["url"], e["summary"],
             state.iso(e["date"]) if e["date"] else None, stamp, state.iso(at),
             state.STALE if note else state.PENDING, "mechanical" if note else None, note,
             stamp if note else None)).lastrowid
        conn.executemany("INSERT OR IGNORE INTO item_keys (key, item) VALUES (?,?)",
                         [(k, item) for k in mech.identity_keys(e["title"], e["summary"], e["url"], e["guid"])])
        if not note:
            open_ids.append(item)
    return open_ids


def published_stories(repo, now, days=state.HISTORY_DAYS):
    """Stories the writers published in the window: [{ref, at, title, summary, url}]."""
    dedup.INDEX_DIR = os.path.join(repo, "index", "stories")
    out = []
    for r in dedup.load_recent_index(days, as_of=now.date()):
        out.append({"ref": "s:" + r["id"], "title": r.get("headline") or "",
                    "summary": r.get("summary") or "", "url": r.get("url") or "",
                    "at": dt.datetime.fromisoformat(r["date"] + "T12:00:00+00:00")})
    return out


def key_index(conn, stories, now):
    """{identity key: [(ref, when)]} over published stories and stored items, oldest first."""
    index = {}
    for s in stories:
        for k in mech.identity_keys(s["title"], s["summary"], s["url"]):
            index.setdefault(k, []).append((s["ref"], s["at"]))
    since = state.iso(now - dt.timedelta(days=state.HISTORY_DAYS))
    for r in conn.execute("SELECT k.key, i.id, i.at FROM item_keys k JOIN items i ON i.id = k.item"
                          " WHERE i.at >= ? AND i.status != ?", (since, state.PENDING)):
        index.setdefault(r["key"], []).append(("i:%d" % r["id"], state.parse(r["at"])))
    for rows in index.values():
        rows.sort(key=lambda x: x[1])
    return index


def stage_mechanical(conn, stories, now):
    """Settle the open items that share an identity key with an earlier one. Returns how many."""
    index, settled = key_index(conn, stories, now), 0
    for r in conn.execute("SELECT id, at FROM items WHERE status=? ORDER BY at, id",
                          (state.PENDING,)).fetchall():
        keys = [k["key"] for k in conn.execute("SELECT key FROM item_keys WHERE item=?", (r["id"],))]
        at = state.parse(r["at"])
        hit = mech.match(keys, at, index)
        if hit:
            state.settle(conn, r["id"], state.SAME, "mechanical", now, match=hit[0], note=hit[1][:200])
            settled += 1
        for k in keys:                      # later items of this tick compare with this one too
            index.setdefault(k, []).append(("i:%d" % r["id"], at))
    return settled


# --- commands ------------------------------------------------------------------------------

def tick(conn, repo, feeds, now, fetch=fetch_feed):
    """One pass. Every stage commits, so a tick that dies resumes at the item it was on."""
    t0 = time.time()
    entries, polled = poll(conn, feeds, now, fetch=fetch)
    ingest(conn, feeds, entries, now)
    conn.commit()
    stories = published_stories(repo, now)
    stage_mechanical(conn, stories, now)
    conn.commit()
    state.prune(conn, now)
    conn.commit()
    got = dict(conn.execute("SELECT status, COUNT(*) FROM items WHERE first_seen=? GROUP BY status",
                            (state.iso(now),)).fetchall())
    log("feeds: %(ok)d read, %(unchanged)d unchanged, %(failed)d failed, %(waiting)d waiting" % polled
        + " | first seen: %d (%s)" % (sum(got.values()), ", ".join("%d %s" % (n, s) for s, n in sorted(got.items())))
        + " | %.1f s" % (time.time() - t0))
    return got


def cmd_tick(a):
    os.makedirs(os.path.dirname(os.path.abspath(a.db)), exist_ok=True)
    with open(a.db + ".lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("another tick is running, nothing done")
            return 0
        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        log("== tick %s ==" % state.iso(now))
        conn = state.connect(a.db)
        try:
            tick(conn, a.repo, load_feeds(a.feeds or os.path.join(a.repo, "sources", "feeds.yml")), now)
        finally:
            conn.close()
    return 0


def cmd_status(a):
    if not os.path.exists(a.db):
        log("no state yet at %s" % a.db)
        return 0
    conn = state.connect(a.db)
    for table in ("feeds", "seen", "items", "vectors", "decisions"):
        log("%-10s %d" % (table, conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]))
    for r in conn.execute("SELECT status, stage, COUNT(*) n FROM items GROUP BY status, stage ORDER BY n DESC"):
        log("  %-12s %-11s %d" % (r["status"], r["stage"] or "-", r["n"]))
    for r in conn.execute("SELECT name, last_status, fails, backoff_until FROM feeds WHERE fails > 0 ORDER BY name"):
        log("  failing: %s, status %s, %d in a row, waiting until %s"
            % (r["name"], r["last_status"], r["fails"], r["backoff_until"] or "the next tick"))
    conn.close()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", default=state.DEFAULT_DB, help="state file")
    ap.add_argument("--repo", default=_REPO, help="checkout whose index/stories is read")
    ap.add_argument("--feeds", help="feed list (default: sources/feeds.yml of --repo)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tick", help="one pass over the feeds").set_defaults(fn=cmd_tick)
    sub.add_parser("status", help="what the state file holds").set_defaults(fn=cmd_status)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
