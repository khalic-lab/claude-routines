"""The desk sheet: what the lane found for one edition, in one file its writer reads first.

    build(conn, repo, feeds, slug, since, now)   the sheet as a dict
    write_due(conn, repo, feeds, now, out)       write the sheets of the editions about to start

A sheet lists stories, not items: copies of one story are one entry with all its outlets. Nothing is
hidden or cut. A story that was already published, or first reported before this edition's window, is
there with that mark, because a wrong `same` must not lose a story. The most reported stories carry the
article's text, read from the Mac.

The bridge carries the file to main (index/desk/<slug>.json); writers read it with tools/desk.py.
arXiv is left out: hundreds of papers a day, which the writers sweep with tools/arxiv_window.py.
"""
import concurrent.futures
import datetime as dt
import ipaddress
import json
import os
import socket
import subprocess
import sys
import tempfile
import urllib.parse

import lane
import mech
import state

sys.path.insert(0, os.path.join(lane._REPO, "tools", "health"))
import schedule  # noqa: E402

DESKS = ("news",)                 # the editions whose writer reads a sheet; the others follow after News
LEAD = dt.timedelta(hours=2)      # two hourly ticks, so one missed tick does not cost the sheet
OVERLAP = dt.timedelta(hours=3)   # what appeared while the last edition was being written
TEXTS = 40                        # stories that carry their article's text
TRIES = 3                         # outlets tried for one text
TEXT_CHARS, ENOUGH_CHARS = 5000, 1200
SUMMARY_CHARS = 300
PAGE_BYTES, PARSE_SECONDS, REDIRECTS = 5_000_000, 15, 6
SURE_KEYS = ("url:", "arxiv:", "doi:")    # the same document, not only the same title


def _domain(feeds, r):
    return r["domain"] or feeds.get(r["feed"], {}).get("domain") or r["feed"]


def became(conn, stories):
    """{item: the published story made from it}. A published story is usually made from an item here, which was
    `new` when it came."""
    by_key = {}
    for s in stories:
        for k in mech.identity_keys(s["title"], s["summary"], s["url"]):
            if k.startswith(SURE_KEYS):
                by_key[k] = s["ref"]
    return {"i:%d" % r["item"]: by_key[r["key"]] for r in conn.execute("SELECT key, item FROM item_keys") if r["key"] in by_key}


def gather(conn, feeds, stories, slug, since):
    """The desk's stories first seen in the window, those in most outlets first, each with its marks.

    The window goes by when the lane first saw an item, not by its date: a journal or a central bank
    dates an item at midnight, and a feed can show it days later. Items the lane has not settled yet
    are listed too, marked as not checked."""
    original = lane.originals(conn)
    published = {s["ref"]: s for s in stories}
    printed = became(conn, stories)

    def home(ref):
        first = original(ref)
        return printed.get(ref) or printed.get(first) or first

    rows = {"i:%d" % r["id"]: r for r in conn.execute("SELECT * FROM items")}
    groups = {}
    for ref, r in rows.items():
        if r["first_seen"] >= state.iso(since) and r["status"] != state.STALE and not r["feed"].startswith("arxiv-"):
            groups.setdefault(home(ref), []).append(r)
    out = []
    for root, members in groups.items():
        if not any(slug in feeds.get(r["feed"], {}).get("streams", ()) for r in members):
            continue
        members.sort(key=lambda r: (r["at"], r["id"]))
        links = {}                  # every article, also two of one outlet: calling them the same can be wrong
        for r in members:
            links.setdefault((_domain(feeds, r), r["url"] or r["title"]), {
                "domain": _domain(feeds, r), "lang": feeds.get(r["feed"], {}).get("lang", "en"),
                "title": r["title"], "url": r["url"], "at": r["at"]})
        head = rows.get(root)
        story = {"title": members[0]["title"], "at": members[0]["at"], "outlets": list(links.values()),
                 "topics": next((r["topics"].split(",") for r in [head] + members if r and r["topics"]), []),
                 "summary": next((r["summary"][:SUMMARY_CHARS] for r in members if r["summary"]), ""),
                 "unjudged": any(r["unjudged"] or r["status"] == state.PENDING for r in members)}
        if root in published:
            story["published"] = {"day": published[root]["at"].date().isoformat(), "title": published[root]["title"]}
        elif head is not None and head["first_seen"] < state.iso(since):
            story["first_reported"] = {"day": head["at"][:10], "title": head["title"]}
        lead = next((r for r in [head] + members if r and r["status"] == state.DEVELOPMENT and r["match"]), None)
        before = home(lead["match"]) if lead is not None else root
        if before != root and before in published:
            story["follows"] = {"day": published[before]["at"].date().isoformat(),
                                "title": published[before]["title"], "published": True}
        elif before != root and before in rows:
            story["follows"] = {"day": rows[before]["at"][:10], "title": rows[before]["title"], "published": False}
        out.append(story)
    out.sort(key=lambda s: s["at"], reverse=True)
    out.sort(key=lambda s: ("published" in s or "first_reported" in s, -len({o["domain"] for o in s["outlets"]})))
    return out


# --- article text --------------------------------------------------------------------------

def public_address(host, port, resolve=socket.getaddrinfo):
    """An address of this host, or None unless all of them are on the public internet. Feeds are written
    by others, and the Mac can reach machines the internet cannot."""
    try:
        found = [ipaddress.ip_address(a[4][0].split("%")[0]) for a in resolve(host, port, type=socket.SOCK_STREAM)]
    except (OSError, ValueError, UnicodeError):
        return None
    return str(found[0]) if found and all(a.is_global and not a.is_multicast for a in found) else None


def _get(url, out, address):
    """One request, no redirect followed. Returns (HTTP code, content type, where it redirects to)."""
    parts = urllib.parse.urlsplit(url)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    pin = "%s:%d:%s" % (parts.hostname, port, "[%s]" % address if ":" in address else address)
    run = subprocess.run(["curl", "-gsS", "--compressed", "--max-time", "20", "-A", lane.USER_AGENT, "--noproxy", "*",
                          "--proto", "=http,https", "--resolve", pin, "--max-filesize", str(PAGE_BYTES), "-o", out,
                          "-w", "%{http_code}\n%{content_type}\n%{redirect_url}", "--", url],
                         capture_output=True, text=True, env=lane.clean_env())
    code, kind, target = (run.stdout.split("\n") + ["", "", ""])[:3]
    return ("000" if run.returncode else code), kind, target


def read_article(url, get=_get, address=public_address):
    """The article's readable text, or '' when there is none to be had."""
    with tempfile.TemporaryDirectory(prefix="desk-") as tmp:
        body = os.path.join(tmp, "page.html")
        for _ in range(REDIRECTS):
            parts = urllib.parse.urlsplit(url or "")
            if parts.scheme not in ("http", "https") or not parts.hostname:
                return ""
            at = address(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
            if at is None:
                return ""
            code, kind, target = get(url, body, at)
            if code[:1] != "3" or not target:
                break
            url = target
        else:
            return ""
        if code != "200" or "html" not in kind.lower() or not os.path.exists(body) \
                or os.path.getsize(body) > PAGE_BYTES:
            return ""
        # In its own process: a malformed page can keep the parser busy for hours.
        run = subprocess.run([sys.executable, os.path.join(lane._REPO, "tools", "feeds.py"), "text", "--article-only",
                              "--max", "0", body], capture_output=True, text=True, timeout=PARSE_SECONDS)
        return run.stdout.strip()


def add_texts(found, read=read_article):
    """Give the first TEXTS stories the first full text among their first TRIES links. A short one is a
    paywall's teaser or a cookie notice more often than an article, so it is not shown as one."""
    def one(story):
        for o in story["outlets"][:TRIES]:
            try:
                text = read(o["url"])
            except Exception as exc:         # one page costs that page only
                lane.log("  desk: %s not read: %s" % (o["domain"], str(exc)[:100]))
                continue
            if len(text) >= ENOUGH_CHARS:
                return text, o["url"]
        return "", None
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
    add_texts(found, read)
    for n, s in enumerate(found, 1):
        s["n"] = n
    return {"slug": slug, "built": state.iso(now), "since": state.iso(since), "stories": found,
            "feeds_read": sorted(set(mine) - set(unread)),
            "feeds_unread": unread}


def due(repo, feeds, now):
    """[(slug, start of its window)] for the editions that start within LEAD."""
    out = []
    for row in schedule.load(repo):
        if row["slug"] in DESKS and schedule.fires_between(row["cron"], now, now + LEAD):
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
        try:
            sheet = build(conn, repo, feeds, slug, since, now, read)
            save(sheet, out)
        except Exception as exc:             # one desk's trouble costs that desk only
            lane.log("desk %s: no sheet, %s: %s" % (slug, type(exc).__name__, str(exc)[:200]))
            continue
        lane.log("desk %s: %d stories, %d with text, %d feeds not read lately" % (
            slug, len(sheet["stories"]), sum("text" in s for s in sheet["stories"]), len(sheet["feeds_unread"])))
