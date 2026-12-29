"""What the lane knows about its own health, written to one file after every tick.

`trouble` keeps when each problem began, so whoever reads the file decides how long is too long.
tools/health/lane.py, run by the bridge, reads it and does the alerting. The lane itself notifies nobody:
a tick that dies leaves an old file, and that is the alarm.
"""
import json
import os

import state


def note(conn, kind, detail, now):
    """Record a problem that is there (`detail`) or gone (None). A lasting one keeps its first date."""
    if detail is None:
        conn.execute("DELETE FROM trouble WHERE kind=?", (kind,))
    else:
        conn.execute("INSERT INTO trouble (kind, since, detail) VALUES (?,?,?)"
                     " ON CONFLICT(kind) DO UPDATE SET detail=excluded.detail", (kind, state.iso(now), detail[:200]))


def note_feeds(conn, feeds, now):
    failing = {r["name"]: r["last_status"] for r in conn.execute("SELECT name, last_status FROM feeds WHERE fails > 0")
               if r["name"] in feeds}
    for r in conn.execute("SELECT kind FROM trouble WHERE kind LIKE 'feed:%'").fetchall():
        if r["kind"][5:] not in failing:
            note(conn, r["kind"], None, now)
    for name, status in failing.items():
        note(conn, "feed:" + name, "no answer" if status == "000" else "HTTP %s" % status, now)


def month_usd(conn, now):
    return conn.execute("SELECT COALESCE(SUM(usd), 0) FROM spend WHERE day LIKE ?", (state.iso(now)[:7] + "%",)).fetchone()[0]


def add_spend(conn, now, calls, usd):
    conn.execute("INSERT INTO spend (day, calls, usd) VALUES (?,?,?) ON CONFLICT(day) DO UPDATE SET"
                 " calls = calls + excluded.calls, usd = usd + excluded.usd", (state.iso(now)[:10], calls, usd))


def _save(path, out):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, path)


def started(path, now):
    """Note that a tick began: a long one, after sleep, is not a job that has stopped."""
    try:
        with open(path, encoding="utf-8") as fh:
            out = dict(json.load(fh))
    except (OSError, ValueError, TypeError):
        out = {}
    _save(path, dict(out, started=state.iso(now)))


def write(conn, path, now, engine, cap):
    waiting, oldest = conn.execute("SELECT COUNT(*), MIN(first_seen) FROM items WHERE status=?",
                                   (state.PENDING,)).fetchone()
    out = {"at": state.iso(now), "started": state.iso(now), "engine": engine, "waiting": waiting, "oldest_waiting": oldest,
           "month_usd": round(month_usd(conn, now), 4), "month_cap": cap,
           "trouble": [dict(r) for r in conn.execute("SELECT kind, since, detail FROM trouble ORDER BY kind")]}
    _save(path, out)
