"""The shadow report: what the lane decided, in a form a person can check.

Four questions, one section each:
    1. What did each stage settle, and what did the model cost?
    2. Is every `same` right? Both titles are shown. A wrong one is the error that loses a story.
    3. Of the stories the writers published, which had the lane seen, and did it call any of them
       `same` or `stale`? Those are listed one by one, because they are the possible losses.
    4. Which topics did the fresh items get, and do they fit the ones the writers chose?
"""
import mech
import state


def _title(conn, by_ref, ref):
    if ref in by_ref:
        s = by_ref[ref]
        return "[published %s] %s" % (s["at"].date(), s["title"])
    row = conn.execute("SELECT feed, title, at FROM items WHERE id=?", (ref[2:],)).fetchone() if ref else None
    return "[%s %s] %s" % (row["feed"], row["at"][:16].replace("T", " "), row["title"]) if row else "(no longer stored)"


def build(conn, stories, first, last, source=None):
    """The report as text, for items first seen from `first` to `last` (dates, UTC, inclusive).
    `source` is where the published stories were read from."""
    span = (first.isoformat(), last.isoformat() + "T99")
    where = "first_seen >= ? AND first_seen < ?"
    by_ref = {s["ref"]: s for s in stories}
    items = conn.execute("SELECT * FROM items WHERE %s ORDER BY at, id" % where, span).fetchall()
    live = [i for i in items if i["status"] != state.STALE]
    out = ["Local lane, %s%s (UTC)" % (first, "" if first == last else " to %s" % last)]
    newest = max((s["at"].date() for s in stories), default=None)
    out.append("Published stories read from %s, newest %s" % (source or "-", newest or "none"))
    if newest is None or newest < last:
        out.append("WARNING: none from the last day of this report. The checks against published stories say"
                   " nothing about the days after %s." % (newest or "the start"))
    out.append("")

    out.append("Items first seen: %d, of which %d were already old and count as history." % (
        len(items), len(items) - len(live)))
    counts = {}
    for i in live:
        counts[(i["stage"] or "waiting", i["status"])] = counts.get((i["stage"] or "waiting", i["status"]), 0) + 1
    for (stage, status), n in sorted(counts.items(), key=lambda x: ("mechanical embeddings model waiting".find(x[0][0]), x[0][1])):
        out.append("  %-11s %-12s %d" % (stage, status, n))
    n, secs, bad = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(secs), 0), SUM(label IS NULL) FROM decisions WHERE item IN"
        " (SELECT id FROM items WHERE %s)" % where, span).fetchone()
    out.append("  model: %d pairs judged in %.0f s, %d without a label; %d items unjudged"
               % (n, secs, bad or 0, sum(i["unjudged"] for i in live)))

    same = [i for i in live if i["status"] == state.SAME]
    out += ["", "Called `same` (%d). A wrong one would have lost a story:" % len(same)]
    for i in same:
        out.append("  - [%s %s] %s" % (i["feed"], i["at"][:16].replace("T", " "), i["title"]))
        how = i["note"] if i["stage"] == "mechanical" else "cosine %.2f, %s" % (i["score"], i["stage"])
        out.append("      = %s  (%s)" % (_title(conn, by_ref, i["match"]), how))

    fresh = [i for i in live if i["status"] in (state.NEW, state.DEVELOPMENT)]
    tally = {}
    for i in fresh:
        main = "none given" if i["topics"] is None else i["topics"].split(",")[0] or "no answer"
        tally[main] = tally.get(main, 0) + 1
    out += ["", "Topics of the %d fresh items, the main one: %s" % (
        len(fresh), ", ".join("%s %d" % x for x in sorted(tally.items(), key=lambda x: (-x[1], x[0]))) or "-")]

    todays = [s for s in stories if first <= s["at"].date() <= last]
    met, lost, fits, misfits, without = 0, [], 0, [], 0
    for s in todays:
        # Only what makes it the same document. A shared title or a cited paper is another item's, and
        # that one being `new` must not hide the loss of this one.
        keys = sorted(k for k in mech.identity_keys(s["title"], s["summary"], s["url"])
                      if k.startswith(("url:", "arxiv:", "doi:")))
        rows = conn.execute("SELECT i.* FROM items i JOIN item_keys k ON k.item = i.id WHERE k.key IN (%s)"
                            " ORDER BY i.at" % ",".join("?" * len(keys)), keys).fetchall() if keys else []
        met += bool(rows)
        # Settled against the published story itself: the writer was first, nothing was lost.
        if rows and all(r["status"] in (state.SAME, state.STALE) and r["match"] != s["ref"] for r in rows):
            lost.append((s, rows[0]))
        tagged = next((r for r in rows if r["topics"]), None)
        if tagged and s["topics"]:
            if set(tagged["topics"].split(",")) & set(s["topics"]):
                fits += 1
            else:
                misfits.append((s, tagged))
        elif s["topics"] and any(r["status"] in (state.NEW, state.DEVELOPMENT) for r in rows):
            without += 1
    out += ["", "Published stories: %d, of which the lane had the same document for %d." % (len(todays), met)]
    out.append("Published, but `same` or `stale` in the lane (%d):" % len(lost))
    for s, i in lost:
        why = i["note"] if i["status"] == state.STALE else "same as " + _title(conn, by_ref, i["match"])
        out.append("  - %s\n      %s: %s" % (s["title"], i["status"], why))
    out += ["", "Topics on the same document: %d of %d share one with the writer's; %d more got none from the lane."
            % (fits, fits + len(misfits), without)]
    for s, i in misfits:
        out.append("  - %s\n      writer: %s; lane: %s" % (s["title"], ",".join(s["topics"]), i["topics"]))
    return "\n".join(out)
