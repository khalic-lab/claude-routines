#!/usr/bin/env python3
"""Read the desk sheet: the stories the Mac's local lane found for this edition.

    desk.py list --slug news [--all]    the numbered stories, one line each
    desk.py show --slug news 3 7 12     those stories in full: every outlet's link, and the article's text

The sheet is index/desk/<slug>.json, built on the Mac shortly before the edition (tools/local/desk_sheet.py).
When it is missing or older than MAX_AGE_HOURS, `list` says so and the edition works from the source
plan alone. Every text shown is written to the fetch log, so the footer counts it as a read page.
Stdlib only; exit 0 unless the arguments are wrong.
"""
import argparse
import datetime as dt
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import fetch  # noqa: E402

MAX_AGE_HOURS = 6
NEW_SHOWN, MARKED_SHOWN = 150, 25     # lines of each part, unless --all


def load(root, slug, now):
    """(sheet, None) or (None, why it cannot be used)."""
    path = os.path.join(root, "index", "desk", slug + ".json")
    try:
        with open(path, encoding="utf-8") as fh:
            sheet = json.load(fh)
        built = dt.datetime.strptime(sheet["built"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        sheet["stories"][0:0]
    except FileNotFoundError:
        return None, "there is none for this desk"
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return None, "it cannot be read (%s)" % type(exc).__name__
    age = (now - built).total_seconds() / 3600
    if not -1 <= age <= MAX_AGE_HOURS:
        return None, "it is from %s, too old for this edition" % sheet["built"]
    return sheet, None


def mark(s):
    out = []
    if "published" in s:
        out.append("ALREADY PUBLISHED %(day)s: %(title)s" % s["published"])
    if "first_reported" in s:
        out.append("FIRST REPORTED %(day)s: %(title)s" % s["first_reported"])
    if "follows" in s:
        f = s["follows"]
        out.append("follows %s%s: %s" % ("our story of " if f["published"] else "", f["day"], f["title"]))
    if s.get("unjudged"):
        out.append("not checked for repeats")
    return out


def line(s):
    outlets = ", ".join(dict.fromkeys(
        "%s%s" % (o["domain"], "" if o["lang"] == "en" else " (%s)" % o["lang"]) for o in s["outlets"]))
    cells = ["[%d] %s" % (s["n"], s["at"][:16].replace("T", " ")), "/".join(s["topics"]) or "-", s["title"], outlets]
    return " | ".join(cells + mark(s) + (["text"] if s.get("text") else []))


def cmd_list(sheet, everything):
    old = [s for s in sheet["stories"] if "published" in s or "first_reported" in s]
    new = [s for s in sheet["stories"] if s not in old]
    print("Desk sheet %s, built %s, stories since %s (UTC). Most reported first." % (
        sheet["slug"], sheet["built"], sheet["since"]))
    print("Feeds covered, no need to fetch them again: %s" % (", ".join(sheet["feeds_read"]) or "none"))
    if sheet["feeds_unread"]:
        print("Feeds NOT covered, fetch them yourself: %s" % ", ".join(sheet["feeds_unread"]))
    first = new if everything else new[:NEW_SHOWN]
    print("\n## New or developing: %d%s" % (len(new), "" if len(first) == len(new) else
                                            ", the %d most reported shown (--all for the rest)" % len(first)))
    for s in first:
        print(line(s))
    shown = old if everything else old[:MARKED_SHOWN]
    if old:
        print("\n## Marked as repeats: %d%s. A mark can be wrong: when one matters, `show` it and decide." % (
            len(old), "" if len(shown) == len(old) else ", %d shown (--all for the rest)" % len(shown)))
        for s in shown:
            print(line(s))


def cmd_show(sheet, numbers, log_path):
    by_n = {s["n"]: s for s in sheet["stories"]}
    for n in numbers:
        s = by_n.get(n)
        if s is None:
            print("== [%d] is not in this sheet\n" % n)
            continue
        print("== [%d] %s" % (n, s["title"]))
        for m in mark(s):
            print("   " + m)
        for o in s["outlets"]:
            print("- %s %s | %s | %s" % (o["at"][:16].replace("T", " "), o["domain"], o["title"], o["url"]))
        if s.get("text"):
            print("Text of %s:%s\n%s" % (s["text_url"], " (cut)" if s.get("text_cut") else "", s["text"]))
            fetch._log(log_path, s["text_url"], "desk", 200, True)
        else:
            print("No text here; fetch a link above to cite it. Feed summary: %s" % (s["summary"] or "none"))
        print()


def main(argv=None, now=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=("list", "show"))
    ap.add_argument("numbers", nargs="*", type=int)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--all", action="store_true", help="list every story")
    ap.add_argument("--root", default=os.path.dirname(_HERE))
    ap.add_argument("--fetch-log", default=fetch.DEFAULT_LOG)
    a = ap.parse_intermixed_args(argv)
    sheet, why = load(a.root, a.slug, now or dt.datetime.now(dt.timezone.utc))
    if sheet is None:
        print("NO DESK SHEET: %s. Work from the source plan alone." % why)
        return 0
    if a.what == "list":
        cmd_list(sheet, a.all)
    else:
        cmd_show(sheet, a.numbers, a.fetch_log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
