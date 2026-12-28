"""The desk sheet: what the lane found for one edition, in one file its writer reads first.

    build(conn, repo, feeds, slug, since, now)   the sheet as a dict
    write_due(conn, repo, feeds, now, out)       write the sheets of the editions about to start

A sheet lists stories, not items: copies of one story are one entry with all its outlets. Nothing is
hidden. A story that was already published, or first reported before this edition's window, is there
with that mark, because a wrong `same` must not lose a story. What does not fit under MAX_STORIES is
counted. The most reported stories carry the article's text, read from the Mac.

The bridge carries the file to main (index/desk/<slug>.json); writers read it with tools/desk.py.
arXiv is left out: hundreds of papers a day, which the writers sweep with tools/arxiv_window.py.
"""
import concurrent.futures
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile

import lane
import state

sys.path.insert(0, os.path.join(lane._REPO, "tools", "health"))
import schedule  # noqa: E402

LEAD = dt.timedelta(hours=2)      # two hourly ticks, so one missed tick does not cost the sheet
OVERLAP = dt.timedelta(hours=3)   # what appeared while the last edition was being written
MAX_STORIES = 150
TEXTS = 40                        # stories that carry their article's text
TRIES = 3                         # outlets tried for one text
TEXT_CHARS, ENOUGH_CHARS = 5000, 1200
SUMMARY_CHARS = 300


def _domain(feeds, r):
    return r["domain"] or feeds.get(r["feed"], {}).get("domain") or r["feed"]


def gather(conn, feeds, stories, slug, since):
    """The desk's stories in the window, most outlets first, each with its marks."""
    original = lane.originals(conn)
    published = {s["ref"]: s for s in stories}
    rows = {"i:%d" % r["id"]: r for r in conn.execute("SELECT * FROM items WHERE status != ?", (state.PENDING,))}
    groups = {}
    for ref, r in rows.items():
        if r["at"] >= state.iso(since) and r["status"] != state.STALE and not r["feed"].startswith("arxiv-"):
            groups.setdefault(original(ref), []).append(r)
    out = []
    for root, members in groups.items():
        if not any(slug in feeds.get(r["feed"], {}).get("streams", ()) for r in members):
            continue
        members.sort(key=lambda r: (r["at"], r["id"]))
        outlets = {}
        for r in members:
            outlets.setdefault(_domain(feeds, r), {
                "domain": _domain(feeds, r), "lang": feeds.get(r["feed"], {}).get("lang", "en"),
                "title": r["title"], "url": r["url"], "at": r["at"]})
        head = rows.get(root)
        story = {"title": members[0]["title"], "at": members[0]["at"], "outlets": list(outlets.values()),
                 "topics": next((r["topics"].split(",") for r in [head] + members if r and r["topics"]), []),
                 "summary": next((r["summary"][:SUMMARY_CHARS] for r in members if r["summary"]), ""),
                 "unjudged": any(r["unjudged"] for r in members)}
        if root in published:
            story["published"] = {"day": published[root]["at"].date().isoformat(), "title": published[root]["title"]}
        elif head is not None and head["at"] < state.iso(since):
            story["first_reported"] = {"day": head["at"][:10], "title": head["title"]}
        lead = next((r for r in [head] + members if r and r["status"] == state.DEVELOPMENT and r["match"]), None)
        if lead is not None:
            before = original(lead["match"])
            if before in published:
                story["follows"] = {"day": published[before]["at"].date().isoformat(),
                                    "title": published[before]["title"], "published": True}
            elif before in rows:
                story["follows"] = {"day": rows[before]["at"][:10], "title": rows[before]["title"], "published": False}
        out.append(story)
    out.sort(key=lambda s: s["at"], reverse=True)
    out.sort(key=lambda s: ("published" in s or "first_reported" in s, -len(s["outlets"])))
    return out


def read_article(url):
    """The article's readable text, or '' when the page cannot be read."""
    if not (url or "").startswith(("https://", "http://")):
        return ""
    with tempfile.TemporaryDirectory(prefix="desk-") as tmp:
        body = os.path.join(tmp, "page.html")
        run = subprocess.run(["curl", "-gsSL", "--compressed", "--max-time", "20", "-A", lane.USER_AGENT,
                              "--max-filesize", str(lane.MAX_BYTES), "-o", body, "-w", "%{http_code}", "--", url],
                             capture_output=True, text=True, env=lane.clean_env())
        if run.stdout.strip() != "200" or not os.path.exists(body):
            return ""
        with open(body, "rb") as fh:
            return lane.feedreader.extract_text(fh.read().decode("utf-8", "replace")).strip()


def add_texts(found, read=read_article):
    """Give the first TEXTS stories the longest text among their first TRIES outlets."""
    def one(story):
        best = ("", None)
        for o in story["outlets"][:TRIES]:
            try:
                text = read(o["url"])
            except Exception as exc:         # one page costs that page only
                lane.log("  desk: %s not read: %s" % (o["domain"], str(exc)[:100]))
                continue
            if len(text) > len(best[0]):
                best = (text, o["url"])
            if len(text) >= ENOUGH_CHARS:
                break
        return best
    chosen = found[:TEXTS]
    with concurrent.futures.ThreadPoolExecutor(lane.HOSTS_AT_ONCE) as pool:
        for story, (text, url) in zip(chosen, pool.map(one, chosen)):
            if text:
                story.update(text=text[:TEXT_CHARS], text_url=url, text_cut=len(text) > TEXT_CHARS)


def build(conn, repo, feeds, slug, since, now, read=read_article):
    found = gather(conn, feeds, lane.published_stories(repo, now), slug, since)
    mine = {n: f for n, f in feeds.items() if slug in f["streams"] and not n.startswith("arxiv-")}
    last = {r["name"]: r["last_ok"] for r in conn.execute("SELECT name, last_ok FROM feeds")}
    fresh = state.iso(now - LEAD - dt.timedelta(hours=1))
    unread = sorted(n for n in mine if (last.get(n) or "") < fresh)
    kept = found[:MAX_STORIES]
    add_texts(kept, read)
    for n, s in enumerate(kept, 1):
        s["n"] = n
    return {"slug": slug, "built": state.iso(now), "since": state.iso(since), "stories": kept,
            "left_out": len(found) - len(kept), "feeds_read": sorted(set(mine) - set(unread)),
            "feeds_unread": unread}


def due(repo, feeds, now):
    """[(slug, start of its window)] for the editions that start within LEAD."""
    slugs = {s for f in feeds.values() for s in f["streams"]}
    out = []
    for row in schedule.load(repo):
        if row["slug"] in slugs and schedule.fires_between(row["cron"], now, now + LEAD):
            before = schedule.fires_between(row["cron"], now - dt.timedelta(days=8), now)
            out.append((row["slug"], (before[-1] if before else now - dt.timedelta(days=7)) - OVERLAP))
    return out


def save(sheet, out):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, sheet["slug"] + ".json")
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(sheet, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    os.replace(path + ".tmp", path)
    return path


def write_due(conn, repo, feeds, now, out, read=read_article):
    for slug, since in due(repo, feeds, now):
        sheet = build(conn, repo, feeds, slug, since, now, read)
        save(sheet, out)
        lane.log("desk %s: %d stories, %d with text, %d left out, %d feeds not read lately" % (
            slug, len(sheet["stories"]), sum("text" in s for s in sheet["stories"]), sheet["left_out"],
            len(sheet["feeds_unread"])))
