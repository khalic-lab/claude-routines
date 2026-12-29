#!/usr/bin/env python3
"""The local lane: poll RSS feeds on the Mac and settle, for each new item, whether it is news.

    lane.py tick       one pass: poll, then mechanical checks, embeddings, model (in that order)
    lane.py status     what the state file holds
    lane.py report [--day YYYY-MM-DD] [--days N]
                       what each stage settled, every `same` with both titles, and how the
                       stories the writers published look from here

An item reaches a stage only when the one before could not settle it. Verdicts: `stale` (old when
first seen), `same` (already reported), `development` (a further step in a known story), `new`.
An item the models could not be asked about stays open for a later tick, and the desk sheet lists it as
unjudged: the lane never drops an item silently. With `tick --openrouter` both models are hosted
(openrouter.py) and the Mac's own only stand in, within --model-hours. It writes its own state file, a log line and, with `tick --desk`, the desk sheets the writers
read (desk_sheet.py) and, with `tick --live`, the live feed (live.py); nothing in the repository.

Design and contracts: docs/PLAN-2026-12-28-local-first-phases.md.
"""
import argparse
import array
import base64
import concurrent.futures
import datetime as dt
import fcntl
import functools
import hashlib
import heapq
import json
import math
import os
import re
import struct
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
import embed as embedder  # noqa: E402
import feeds as feedreader  # noqa: E402
import judge  # noqa: E402
import lane_health  # noqa: E402
import mech  # noqa: E402
import openrouter  # noqa: E402
import registry  # noqa: E402
import state  # noqa: E402
import topics  # noqa: E402

USER_AGENT = "rss-lane/1.0 (feed reader)"
WINDOW_HOURS = 48
HOSTS_AT_ONCE = 8
FETCH_TIMEOUT = 25
MAX_BYTES = 20_000_000    # one feed; the largest seen is under 2 MB
BACKOFF = dt.timedelta(hours=6)
PACE_SECONDS = {"export.arxiv.org": 4}   # same pace as tools/fetch.py
COMPARE_MIN = 0.62        # below this cosine two items are unrelated (plan, 4.6)
NEIGHBOURS = 3
SHARED_BY = 3            # a link this many entries of one answer share is not an item's own
GIVE_UP = 3              # failed questions about one item before it counts as new, unjudged
TOPIC_HOURS = 48         # an item still without topics after this stays without
MODEL_BUDGET = 900        # seconds of model time in one tick; what is left waits for the next
EMBED_CHUNK = 512        # vectors are saved after this many, so a failure keeps what was done
VECTOR_MODEL = "%s@%s" % (embedder.REPO_ID.split("/")[1], embedder.REVISION[:8])
# The owner's shell points these at a bundle curl rejects, and then every HTTPS request fails.
DATA_CLONE = os.path.join(os.environ.get("LANE_DIR") or "/usr/local/src/claude-routines-local", "data")
_CA_VARS = ("CURL_CA_BUNDLE", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE")


def clean_env():
    return {k: v for k, v in os.environ.items() if k not in _CA_VARS}


def log(msg):
    print(msg, flush=True)


# --- feeds ---------------------------------------------------------------------------------

def load_feeds(path, langs=("en", "de", "fr")):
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
               "--max-filesize", str(MAX_BYTES),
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
        if os.path.getsize(body) > MAX_BYTES:
            out["error"] = "larger than %d bytes" % MAX_BYTES
        else:
            out["entries"] = feedreader.read_entries(body)
        return out


def poll(conn, feeds, now, fetch=fetch_feed, sleep=time.sleep):
    """Fetch every feed that is due, at most HOSTS_AT_ONCE hosts at a time and one request per
    host at a time. Returns ([(name, entry, when the feed was last read, or None)], counts)."""
    rows = {r["name"]: dict(r) for r in conn.execute("SELECT * FROM feeds")}
    due, waiting = {}, 0
    for name, feed in feeds.items():
        prior = rows.get(name) or {}
        if prior.get("url") != feed["url"]:
            # A changed address has no validators and no back-off, but the last good read stands:
            # an address usually changes after an outage, and what appeared meanwhile is news.
            prior = {"last_ok": prior.get("last_ok")}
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
            try:
                res = fetch(feed["url"], prior)
            except Exception as exc:        # whatever one feed serves, it costs that feed only
                res = {"status": "err", "entries": None,
                       "error": "%s: %s" % (type(exc).__name__, str(exc)[:140])}
            out.append((name, feed, prior, res))
        return out

    entries, counts = [], {"ok": 0, "unchanged": 0, "failed": 0, "waiting": waiting}
    stamp = state.iso(now)
    with concurrent.futures.ThreadPoolExecutor(HOSTS_AT_ONCE) as pool:
        results = [r for group in pool.map(one_host, sorted(due.items())) for r in group]
    for name, feed, prior, res in results:
        good = res["status"] == "304" or res["entries"] is not None
        if res["status"] == "304":
            counts["unchanged"] += 1
            # Unchanged: what it showed last time it shows now. Older keys keep ageing.
            conn.execute("UPDATE seen SET last_seen=? WHERE feed=? AND last_seen=?",
                         (stamp, name, prior.get("last_ok")))
        elif good:
            counts["ok"] += 1
            entries += [(name, e, state.parse(prior.get("last_ok"))) for e in res["entries"]]
        else:
            counts["failed"] += 1
            log("  feed %s: %s %s" % (name, res["status"], res["error"] or ""))
        keep = prior if res["status"] == "304" or not good else res
        # A refusal (4xx, 5xx) is left alone for six hours. No answer at all is retried next tick.
        backoff = state.iso(now + BACKOFF) if not good and res["status"][:1] in "45" else None
        conn.execute(
            "INSERT OR REPLACE INTO feeds (name, url, etag, last_modified, last_status, last_ok,"
            " fails, backoff_until) VALUES (?,?,?,?,?,?,?,?)",
            (name, feed["url"], keep.get("etag"), keep.get("last_modified"), res["status"],
             stamp if good else prior.get("last_ok"),
             0 if good else (prior.get("fails") or 0) + 1, backoff))
    return entries, counts


# --- stage 1 -------------------------------------------------------------------------------

def why_stale(entry, at, now, window, last_read):
    """Why an item is not news on first sight, or None. The window counts back from the feed's last
    good read, so what was published while the Mac slept is still news."""
    if at < min(now, last_read or now) - window:
        return "older than %d h" % (window.total_seconds() // 3600)
    if not entry["date"] and last_read is None:
        return "undated, on the feed's first poll"
    if mech.is_replacement(entry):
        return "new version of an old paper"
    return None


def host_of(feed):
    return urllib.parse.urlsplit(feed["url"]).netloc.lower()


def shared_keys(entries, feeds):
    """{feed: the links and GUIDs that SHARED_BY or more differently titled entries of one answer have in
    common}. They name a page or a site, not an item. Two entries with one link are common and fine
    (the BBC lists an article under two headlines)."""
    titles = {}
    for name, e, _ in entries:
        for k in mech.seen_keys(e, host_of(feeds[name])):
            titles.setdefault((name, k), set()).add(e["title"])
    out = {}
    for (name, k), t in titles.items():
        if len(t) >= SHARED_BY:
            out.setdefault(name, set()).add(k)
    return out


def store(conn, name, feed, e, now, last_read, shared=frozenset()):
    """Store one entry unless some feed has shown it before. Returns whether it was stored."""
    stamp = state.iso(now)
    host = host_of(feed)
    keys = [k for k in mech.seen_keys(e, host) if k not in shared] or [mech.title_seen_key(e, host)]
    known = conn.execute("SELECT 1 FROM seen WHERE key IN (%s) LIMIT 1" % ",".join("?" * len(keys)),
                         keys).fetchone()
    conn.executemany("INSERT OR REPLACE INTO seen (key, feed, last_seen) VALUES (?,?,?)",
                     [(k, name, stamp) for k in keys])
    if known:
        return False
    at = min(e["date"] or now, now)
    note = why_stale(e, at, now, dt.timedelta(hours=feed.get("window_hours") or WINDOW_HOURS), last_read)
    item = conn.execute(
        "INSERT INTO items (feed, domain, title, url, summary, published, first_seen, at, status,"
        " stage, note, settled_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (name, feed.get("domain"), e["title"], e["url"], e["summary"],
         state.iso(e["date"]) if e["date"] else None, stamp, state.iso(at),
         state.STALE if note else state.PENDING, "mechanical" if note else None, note,
         stamp if note else None)).lastrowid
    conn.executemany("INSERT OR IGNORE INTO item_keys (key, item) VALUES (?,?)",
                     [(k, item) for k in mech.identity_keys(e["title"], e["summary"], e["url"], e["guid"])
                      if not (k.startswith("url:") and "u:" + k[4:] in shared)])
    return True


def ingest(conn, feeds, entries, now):
    """Store the entries no feed has shown before, oldest first. One that has no title yet is left
    for a later tick, and so is one that cannot be stored; both are logged."""
    untitled, shared = 0, shared_keys(entries, feeds)
    for name, keys in sorted(shared.items()):
        log("  feed %s: %d links or GUIDs shared by many entries, told apart without them" % (name, len(keys)))
    for name, e, last_read in sorted(entries, key=lambda x: min(x[1]["date"] or now, now)):
        if not e["title"]:
            untitled += 1
            continue
        conn.execute("SAVEPOINT entry")
        try:
            store(conn, name, feeds[name], e, now, last_read, shared.get(name, frozenset()))
        except Exception as exc:
            conn.execute("ROLLBACK TO entry")
            log("  not stored, %s: %s (%s)" % (name, ascii(e["title"])[:80], str(exc)[:80]))
        conn.execute("RELEASE entry")
    if untitled:
        log("  %d entries without a title, left for later" % untitled)


def published_stories(repo, now, days=state.HISTORY_DAYS):
    """Stories the writers published in the window: [{ref, at, title, summary, url, topics}]."""
    dedup.INDEX_DIR = os.path.join(repo, "index", "stories")
    out = []
    for r in dedup.load_recent_index(days, as_of=now.date()):
        out.append({"ref": "s:" + r["id"], "title": r.get("headline") or "",
                    "summary": r.get("summary") or "", "url": r.get("url") or "",
                    "topics": r.get("topics") or [],
                    "at": dt.datetime.fromisoformat(r["date"] + "T12:00:00+00:00")})
    return out


def key_index(conn, stories, now):
    """{identity key: [(ref, when, is_stale)]} over published stories and settled items, oldest first."""
    index = {}
    for s in stories:
        for k in mech.identity_keys(s["title"], s["summary"], s["url"]):
            index.setdefault(k, []).append((s["ref"], s["at"], False))
    since = state.iso(now - dt.timedelta(days=state.HISTORY_DAYS))
    for r in conn.execute("SELECT k.key, i.id, i.at, i.status FROM item_keys k JOIN items i ON i.id = k.item"
                          " WHERE i.at >= ? AND i.status != ?", (since, state.PENDING)):
        index.setdefault(r["key"], []).append(("i:%d" % r["id"], state.parse(r["at"]), r["status"] == state.STALE))
    for rows in index.values():
        rows.sort(key=lambda x: x[1])
    return index


def originals(conn):
    """A function giving the item a ref was called the same as, followed to the end of the chain (the
    ref itself when it is nobody's copy). Two copies of a story must never be each other's duplicate:
    then neither would be new."""
    parent = {"i:%d" % r["id"]: r["match"] for r in
              conn.execute("SELECT id, match FROM items WHERE status=? AND match IS NOT NULL", (state.SAME,))}

    def original(ref):
        for _ in range(len(parent)):
            if ref not in parent:
                break
            ref = parent[ref]
        return ref
    original.parent = parent
    return original


def stage_mechanical(conn, stories, now):
    """Settle the open items identical to an earlier one. Returns {item id: refs} for the pairs the
    model must look at whatever their cosine."""
    index, original, nominated = key_index(conn, stories, now), originals(conn), {}
    for r in conn.execute("SELECT id, at FROM items WHERE status=? ORDER BY at, id",
                          (state.PENDING,)).fetchall():
        me, at = "i:%d" % r["id"], state.parse(r["at"])
        keys = [k["key"] for k in conn.execute("SELECT key FROM item_keys WHERE item=?", (r["id"],))]
        hit, look = mech.match(keys, at, index, skip=lambda ref: original(ref) == me)
        if hit:
            state.settle(conn, r["id"], state.SAME, "mechanical", now, match=hit[0], note=hit[1][:200])
            original.parent[me] = hit[0]
        elif look:
            nominated[r["id"]] = look
        for k in keys:                      # later items of this tick compare with this one too
            index.setdefault(k, []).append((me, at, False))
    return nominated


# --- stages 2 and 3 ------------------------------------------------------------------------

def run_embedder(rows, timeout=600):
    """{ref: float16 bytes} for [(ref, text)], from a short-lived process in its own environment."""
    if not rows:
        return {}
    run = subprocess.run(["uv", "run", "--quiet", "--locked", "--script", os.path.join(_HERE, "embed.py")],
                         input="".join(json.dumps({"id": r, "text": t}) + "\n" for r, t in rows),
                         capture_output=True, text=True, env=clean_env(), timeout=timeout)
    if run.returncode:
        raise RuntimeError((run.stderr.strip().splitlines() or ["exit %d" % run.returncode])[-1][:200])
    out = {}
    for line in run.stdout.splitlines():
        rec = json.loads(line)
        out[rec["id"]] = base64.b64decode(rec["vec"])
    if set(out) != {r for r, _ in rows}:
        raise RuntimeError("the embedder answered %d of %d texts" % (len(out), len(rows)))
    return out


def _unpack(blob):
    return array.array("f", struct.unpack("<%de" % (len(blob) // 2), blob))


def attach_vectors(conn, records, embed, model=VECTOR_MODEL):
    """Give each record its vector, computing only those the state file does not hold for this
    text and this model."""
    have = {r["ref"]: r for r in conn.execute("SELECT * FROM vectors WHERE model=?", (model,))}
    todo = []
    for rec in records:
        text = dedup.embed_text(rec["title"], rec["summary"])
        rec["hash"] = hashlib.sha256(text.encode()).hexdigest()[:16]
        row = have.get(rec["ref"])
        if row is None or row["text_hash"] != rec["hash"]:
            todo.append((rec["ref"], text))
        else:
            rec["vec"] = _unpack(row["vec"])
    by_ref, began = {rec["ref"]: rec for rec in records}, time.monotonic()
    for start in range(0, len(todo), EMBED_CHUNK):
        if time.monotonic() - began > MODEL_BUDGET:
            raise RuntimeError("out of time, %d of %d texts left for the next tick" % (len(todo) - start, len(todo)))
        for ref, blob in embed(todo[start:start + EMBED_CHUNK]).items():
            rec = by_ref[ref]
            conn.execute("INSERT OR REPLACE INTO vectors (ref, model, text_hash, day, vec) VALUES (?,?,?,?,?)",
                         (ref, model, rec["hash"], rec["at"].date().isoformat(), blob))
            rec["vec"] = _unpack(blob)
        conn.commit()


def item_records(conn, where, args=()):
    out = []
    for r in conn.execute("SELECT * FROM items WHERE %s ORDER BY at, id" % where, args).fetchall():
        keys = conn.execute("SELECT key FROM item_keys WHERE item=?", (r["id"],))
        out.append({"ref": "i:%d" % r["id"], "id": r["id"], "at": state.parse(r["at"]), "title": r["title"],
                    "summary": r["summary"] or "",
                    "docs": {k["key"] for k in keys if k["key"].startswith(("arxiv:", "doi:"))}})
    return out


def candidates(rec, pool, nominated, cut=COMPARE_MIN):
    """The earlier items worth a question, at most NEIGHBOURS: those stage 1 nominated, then those at
    or above the cut-off, each group closest first. Also the closest item overall, for the record.
    Never another paper."""
    query = list(rec["vec"])
    scored = [(math.sumprod(query, p["vec"]), p) for p in pool
              if not mech.distinct_documents(rec["docs"], p["docs"])]
    near = heapq.nlargest(NEIGHBOURS, scored, key=lambda x: x[0])
    named = sorted((x for x in scored if x[1]["ref"] in nominated), key=lambda x: -x[0])
    close = named + [x for x in near if x[0] >= cut and x[1]["ref"] not in nominated]
    return close[:NEIGHBOURS], (near[0] if near else (None, {"ref": None}))


def _side(rec):
    return {"day": rec["at"].date().isoformat(), "title": rec["title"], "summary": rec["summary"]}


def stage_compare(conn, stories, now, nominated, embed=run_embedder, ask=judge.ask, ready=judge.ready,
                  vectors=(VECTOR_MODEL, COMPARE_MIN)):
    """Settle the open items: `new` when nothing earlier is close, else what the model says about
    the closest three. When a model cannot be used, the rest stays open. Returns {calls, secs, waiting,
    unjudged, down}; `down` says why a model could not be used, or is None."""
    stats = {"calls": 0, "secs": 0.0, "waiting": 0, "unjudged": 0, "down": None}
    todo = item_records(conn, "status=?", (state.PENDING,))
    if not todo:
        return stats
    since = state.iso(now - dt.timedelta(days=state.HISTORY_DAYS))
    pool = [dict(s, docs=mech.doc_ids(s["title"], s["summary"], s["url"])) for s in stories]
    pool += item_records(conn, "status != ? AND at >= ?", (state.PENDING, since))
    # A copy of an item that is still open waits for it: the original is the one to compare with.
    original, still_open = originals(conn), {rec["ref"] for rec in todo}
    held = {}
    for p in pool:
        if original(p["ref"]) in still_open:
            held.setdefault(original(p["ref"]), []).append(p)
    pool = [p for p in pool if original(p["ref"]) not in still_open]
    try:
        attach_vectors(conn, pool + todo + [p for copies in held.values() for p in copies], embed, vectors[0])
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as exc:
        log("  no embeddings: %s" % str(exc)[:200])
        stats["waiting"], stats["down"] = len(todo), "no embeddings: %s" % str(exc)[:160]
        return stats
    for n, rec in enumerate(todo):
        close, best = candidates(rec, pool, nominated.get(rec["id"], ()), vectors[1])
        verdicts, down = [], None
        for score, other in close:
            if stats["secs"] > MODEL_BUDGET:
                break
            up, why = ready()
            if not up:
                down = why or "not loaded"
                break
            first, second = sorted((other, rec), key=lambda x: x["at"])
            v = ask(_side(first), _side(second))
            stats["calls"] += 1
            stats["secs"] += v.secs
            conn.execute("INSERT INTO decisions (item, other, score, label, model, secs, at, note)"
                         " VALUES (?,?,?,?,?,?,?,?)", (rec["id"], other["ref"], score, v.label, v.model,
                                                       round(v.secs, 2), state.iso(now), v.note))
            verdicts.append((v.label, score, other["ref"]))
            if v.down:
                down = v.note or "it stopped answering"
                break
            if v.label == state.SAME:
                break
        failed = conn.execute("SELECT COUNT(DISTINCT at) FROM decisions WHERE item=? AND label IS NULL",
                              (rec["id"],)).fetchone()[0]
        if down and failed < GIVE_UP:           # an item that fails every time must not hold up the others
            log("  model not used: %s" % down)
            stats["waiting"], stats["down"] = len(todo) - n, down
            break
        if stats["secs"] > MODEL_BUDGET and len(verdicts) < len(close) and state.SAME not in [v[0] for v in verdicts]:
            stats["waiting"] = len(todo) - n    # this one and the rest are settled by the next tick
            break
        if not close:
            state.settle(conn, rec["id"], state.NEW, "embeddings", now, match=best[1]["ref"], score=best[0])
        else:
            hit = next((v for want in (state.SAME, state.DEVELOPMENT) for v in verdicts if v[0] == want), None)
            unjudged = hit is None and (len(verdicts) < len(close) or any(v[0] is None for v in verdicts))
            stats["unjudged"] += unjudged
            state.settle(conn, rec["id"], hit[0] if hit else state.NEW, "model", now,
                         match=hit[2] if hit else best[1]["ref"], score=hit[1] if hit else best[0],
                         unjudged=unjudged)
        pool += [rec] + held.pop(rec["ref"], [])
        conn.commit()
    return stats


# --- topics --------------------------------------------------------------------------------

def stage_topics(conn, feeds, now, spent=0.0, ask=topics.ask, ready=judge.ready):
    """Give the open topics of the last two days' `new` and `development` items: the feed's own when it
    has one, else the model's. NULL is still to do; '' is asked without a usable answer, not asked
    again. `spent` is the model time this tick has used. Returns {fixed, calls, secs, waiting}."""
    stats, failed = {"fixed": 0, "calls": 0, "secs": 0.0, "waiting": 0}, 0
    rows = conn.execute("SELECT id, feed, domain, title, summary FROM items WHERE status IN (?, ?) AND topics IS NULL"
                        " AND first_seen >= ? ORDER BY at DESC, id DESC",
                        (state.NEW, state.DEVELOPMENT, state.iso(now - dt.timedelta(hours=TOPIC_HOURS)))).fetchall()
    todo = []
    for r in rows:
        own = feeds.get(r["feed"], {}).get("topics")
        if own:
            conn.execute("UPDATE items SET topics=? WHERE id=?", (",".join(own), r["id"]))
            stats["fixed"] += 1
        else:
            todo.append(r)
    conn.commit()
    for n, r in enumerate(todo):
        if spent + stats["secs"] > MODEL_BUDGET or not ready()[0]:
            stats["waiting"] = len(todo) - n
            break
        v = ask(r)
        stats["calls"] += 1
        stats["secs"] += v.secs
        failed = failed + 1 if v.down else 0
        # One failure with the model still up is about this item: give it up, or it would block the
        # older ones every hour. Two in a row, or a model that is gone, are about the model.
        if v.down and (failed > 1 or not ready()[0]):
            stats["waiting"] = len(todo) - n
            break
        conn.execute("UPDATE items SET topics=? WHERE id=?", (v.label or "", r["id"]))
        conn.commit()
    return stats


# --- commands ------------------------------------------------------------------------------

def refresh(repo, lock_age=3600):
    """Bring the lane's private clone to its origin's main. A failure costs freshness, not the tick.

    This throws away whatever the repository holds, so it only touches one that install.sh marked as
    the lane's own (git config lane.private true) and whose top is `repo` itself."""
    def git(*args):
        return subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True)
    top = git("rev-parse", "--show-toplevel").stdout.strip()
    if not top or os.path.realpath(top) != os.path.realpath(repo) \
            or git("config", "--local", "--get", "lane.private").stdout.strip() != "true":
        log("  WARN: published stories not refreshed: %s is not the lane's own clone" % repo)
        return False
    lock = os.path.join(repo, ".git", "index.lock")
    if os.path.exists(lock) and time.time() - os.path.getmtime(lock) > lock_age:
        os.unlink(lock)                     # left by a killed run; nobody else works in this clone
    for cmd in (["fetch", "-q", "origin", "main"], ["reset", "-q", "--hard", "FETCH_HEAD"]):
        run = git(*cmd)
        if run.returncode:
            log("  WARN: published stories not refreshed: %s" % (run.stderr.strip()[:200] or cmd[0]))
            return False
    return True


def in_hours(span, hour):
    """Whether `hour` lies in "FROM-TO" (TO not included; the span may pass midnight). None is always."""
    if not span:
        return True
    a, b = (int(x) for x in span.split("-"))
    return a <= hour < b if a <= b else hour >= a or hour < b


def tick(conn, repo, feeds, now, fetch=fetch_feed, embed=run_embedder, ask=judge.ask, ask_topics=topics.ask,
         ready=judge.ready, models=True, vectors=(VECTOR_MODEL, COMPARE_MIN), failures=None, polling=True):
    """One pass. Every stage commits, so a tick that dies resumes at the item it was on. Without
    `models` it only gathers: what the mechanical checks cannot settle stays open for a later tick.
    Why a model could not be used, if so, is appended to `failures`. Without `polling` it only goes on with what is stored."""
    t0 = time.time()
    entries, polled = poll(conn, feeds if polling else {}, now, fetch=fetch)
    ingest(conn, feeds, entries, now)
    conn.commit()
    stories = published_stories(repo, now)
    nominated = stage_mechanical(conn, stories, now)
    conn.commit()
    if not models:
        state.prune(conn, now)
        conn.commit()
        waiting = conn.execute("SELECT COUNT(*) FROM items WHERE status=?", (state.PENDING,)).fetchone()[0]
        log("feeds: %(ok)d read, %(unchanged)d unchanged, %(failed)d failed, %(waiting)d waiting" % polled
            + " | gathering only: %d items wait for the models | %.1f s" % (waiting, time.time() - t0))
        return {}
    asked = stage_compare(conn, stories, now, nominated, embed=embed, ask=ask, ready=ready, vectors=vectors)
    conn.commit()
    tagged = stage_topics(conn, feeds, now, asked["secs"], ask=ask_topics, ready=ready)
    state.prune(conn, now)
    conn.commit()
    got = dict(conn.execute("SELECT status, COUNT(*) FROM items WHERE first_seen=? GROUP BY status",
                            (state.iso(now),)).fetchall())
    log("feeds: %(ok)d read, %(unchanged)d unchanged, %(failed)d failed, %(waiting)d waiting" % polled
        + " | first seen: %d (%s)" % (sum(got.values()), ", ".join("%d %s" % (n, s) for s, n in sorted(got.items())))
        + " | model: %(calls)d calls, %(secs).1f s, %(unjudged)d unjudged, %(waiting)d waiting" % asked
        + " | topics: %(fixed)d by feed, %(calls)d by model, %(secs).1f s, %(waiting)d waiting" % tagged
        + " | %.1f s" % (time.time() - t0))
    if asked["down"] and failures is not None:
        failures.append(asked["down"])
    return got


def run_tick(conn, a, feeds, now, client=None):
    """One tick with the models that can be used now: the hosted ones; else the Mac's, in their hours; else
    none. Without `client` only the Mac's count. Leaves what it cost and what went wrong in the state."""
    mac = in_hours(a.model_hours, time.localtime().tm_hour)
    engine, failures = "mac" if mac else "none", []
    try:
        if client:
            up, why = client.probe()
            if up:
                engine = "openrouter"
            else:
                log("  hosted models not used: %s" % why)
        use = {}
        if engine == "openrouter":
            use = dict(embed=client.embed, ask=functools.partial(judge.ask, post=client.chat),
                       ask_topics=functools.partial(topics.ask, post=client.chat), ready=client.ready,
                       vectors=(openrouter.VECTOR_MODEL, openrouter.COMPARE_MIN))
        tick(conn, a.repo, feeds, now, models=engine != "none", failures=failures, **use)
        if engine == "openrouter" and mac and (failures or not client.ready()[0]):
            log("  the Mac goes on where the hosted models stopped")
            engine = "mac"
            tick(conn, a.repo, feeds, now, polling=False)
    except BaseException:
        conn.rollback()                     # a feed's new etag without its items would hide them for good
        raise
    finally:
        if client:
            lane_health.add_spend(conn, now, client.calls, client.usd)
            log("  hosted models: %d requests, $%.4f, $%.2f this month"
                % (client.calls, client.usd, lane_health.month_usd(conn, now)))
        conn.commit()
    if client or engine == "mac":
        lane_health.note(conn, "models", (client.why if client else None) or (failures or [None])[0], now)
    lane_health.note_feeds(conn, feeds, now)
    conn.commit()
    return engine


def run_live(conn, feeds, now, client, path, repo):
    """Take what this tick settled into the live feed and write its page data. Its trouble is its own: the
    lane's work is done and saved by then."""
    import live
    calls, usd, why = client.calls, client.usd, None
    try:
        if not client.ready()[0]:
            why = client.why
        elif client.month_usd + client.usd >= openrouter.MONTH_CAP - live.RESERVE:
            why = "the month's budget is spent but for the $%.0f kept to sort the news" % live.RESERVE
        never, reduce = live.weights(repo)
        became = live.desk_sheet.became(conn, published_stories(repo, now))
        if not why:
            got = live.step(conn, feeds, now, client, never=never, reduce=reduce, became=became)
            log("live: %(new)d new, %(major)d moved, %(minor)d with a detail, %(none)d unchanged, %(left)d left out,"
                " %(failed)d failed" % got)
        live.save(conn, feeds, now, path, never, became)
    except Exception as exc:                # whatever it is, it costs the live feed one hour
        conn.rollback()
        why = "%s: %s" % (type(exc).__name__, str(exc)[:140])
    if why:
        log("  live feed: %s" % why)
    lane_health.add_spend(conn, now, client.calls - calls, client.usd - usd)
    lane_health.note(conn, "live", why, now)
    conn.commit()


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
        if a.refresh:
            refresh(a.repo)
        if a.status:
            lane_health.started(a.status, now)
        conn = state.connect(a.db)
        try:
            feeds = load_feeds(a.feeds or os.path.join(_REPO, "sources", "feeds.yml"))
            client = openrouter.Client(lane_health.month_usd(conn, now)) if a.openrouter else None
            engine = run_tick(conn, a, feeds, now, client)
            if a.desk:
                import desk_sheet
                desk_sheet.write_due(conn, a.repo, feeds, now, a.desk)
            if a.live and client:
                run_live(conn, feeds, now, client, a.live, a.repo)
            if a.status:
                lane_health.write(conn, a.status, now, engine, openrouter.MONTH_CAP if client else None)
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


def cmd_report(a):
    import report
    end = dt.date.fromisoformat(a.day) if a.day else dt.datetime.now(dt.timezone.utc).date()
    if not os.path.exists(a.db):
        log("no state yet at %s" % a.db)
        return 0
    conn = state.connect(a.db)
    stories = published_stories(a.repo, dt.datetime(end.year, end.month, end.day, 23, tzinfo=dt.timezone.utc),
                                days=a.days + state.HISTORY_DAYS)
    log(report.build(conn, stories, end - dt.timedelta(days=a.days - 1), end, source=a.repo))
    conn.close()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", default=state.DEFAULT_DB, help="state file")
    ap.add_argument("--repo", help="checkout whose index/stories is read (default: the installed job's own"
                                   " clone, or without one the tree this file is in)")
    ap.add_argument("--feeds", help="feed list (default: sources/feeds.yml next to this code)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    one = sub.add_parser("tick", help="one pass over the feeds")
    one.add_argument("--refresh", action="store_true",
                     help="first hard-reset --repo to its origin's main (the lane's private clone only)")
    one.add_argument("--desk", help="folder for the desk sheets of the editions that start within two hours")
    one.add_argument("--model-hours", metavar="FROM-TO", help="use the Mac's own two models only in these local"
                     " hours, such as 1-6 (default: always)")
    one.add_argument("--openrouter", action="store_true", help="use the hosted models; the Mac's stand in, in their hours")
    one.add_argument("--live", metavar="FILE", help="keep the live feed, and write its page's data there (needs --openrouter)")
    one.add_argument("--status", metavar="FILE", help="write the job's health there (tools/health/lane.py reads it)")
    one.set_defaults(fn=cmd_tick)
    sub.add_parser("status", help="what the state file holds").set_defaults(fn=cmd_status)
    rep = sub.add_parser("report", help="what the lane decided, against what was published")
    rep.add_argument("--day", help="last day of the report, UTC (default: today)")
    rep.add_argument("--days", type=int, default=1, help="how many days, ending at --day")
    rep.set_defaults(fn=cmd_report)
    a = ap.parse_args(argv)
    a.repo = a.repo or (DATA_CLONE if os.path.isdir(os.path.join(DATA_CLONE, "index", "stories")) else _REPO)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
