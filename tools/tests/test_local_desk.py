"""Spec tests for the desk sheet (tools/local/desk.py builds it, tools/desk.py reads it).

Contract: copies of a story are one entry with every outlet; a repeat is marked, never dropped; a story
of another desk is not listed; what does not fit is counted; the text comes from the first outlet that
gives a full one, and one unreadable page costs that page only; a sheet is built only for an edition that
starts within two hours; a missing, broken or old sheet makes the reader say so and exit 0; a text that
is shown is in the fetch log.
"""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_local_lane import NOW, TOOLS, LaneCase, entry, hours_ago, lane, ok, state  # noqa: E402

import desk as builder  # noqa: E402  -- tools/local/desk.py: tools/local is first on sys.path

_spec = importlib.util.spec_from_file_location("desk_reader", os.path.join(TOOLS, "desk.py"))
reader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(reader)

LONG = "x" * builder.ENOUGH_CHARS


class DeskCase(LaneCase):
    def setUp(self):
        super().setUp()
        self.feeds = {"a": {"url": "https://a.org/rss", "domain": "a.org", "lang": "en", "streams": ["news"]},
                      "b": {"url": "https://b.org/rss", "domain": "b.org", "lang": "de", "streams": ["news"]},
                      "s": {"url": "https://s.org/rss", "domain": "s.org", "lang": "en", "streams": ["sports"]}}
        self.pages = {}

    def build(self, slug="news", since=hours_ago(27), now=NOW):
        return builder.build(self.conn, self.repo, self.feeds, slug, since, now, read=lambda u: self.pages.get(u, ""))

    def read(self, *argv, now=NOW):
        log = os.path.join(self.repo, "fetch.log")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = reader.main(list(argv) + ["--slug", "news", "--root", self.repo, "--fetch-log", log], now=now)
        self.assertEqual(code, 0)
        self.fetched = []
        if os.path.exists(log):
            with open(log) as fh:
                self.fetched = [json.loads(l) for l in fh]
        return out.getvalue()

    def save(self, sheet):
        return builder.save(sheet, os.path.join(self.repo, "index", "desk"))


class BuildTest(DeskCase):
    def test_copies_are_one_story_and_the_most_reported_comes_first(self):
        self.near, self.labels = {"Kopie": 0.9}, {("Base", "Kopie"): "same"}
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(9)), entry("Alone", "https://a.org/2", hours_ago(1))),
                   "b": ok(entry("Kopie", "https://b.org/1", hours_ago(5)))})
        got = self.build()["stories"]
        self.assertEqual([(s["n"], s["title"], [o["domain"] for o in s["outlets"]]) for s in got],
                         [(1, "Base", ["a.org", "b.org"]), (2, "Alone", ["a.org"])])
        self.assertEqual(got[0]["outlets"][1], {"domain": "b.org", "lang": "de", "title": "Kopie",
                                                "url": "https://b.org/1", "at": state.iso(hours_ago(5))})

    def test_a_repeat_is_marked_and_listed_last(self):
        self.publish("2026-12-27", "news", id="p1", headline="Base", summary="", url="https://x.org/1")
        self.near = {"Again": 0.9, "Nochmal": 0.9, "More": 0.9}
        self.labels = {("Base", "Again"): "same", ("Base", "Nochmal"): "same", ("Base", "More"): "development"}
        self.tick({"a": ok(entry("Again", "https://a.org/1", hours_ago(3)), entry("More", "https://a.org/2", hours_ago(2))),
                   "b": ok(entry("Nochmal", "https://b.org/1", hours_ago(1)))})
        more, again = self.build()["stories"]
        self.assertEqual(again["published"], {"day": "2026-12-27", "title": "Base"})
        self.assertEqual(more["follows"], {"day": "2026-12-27", "title": "Base", "published": True})
        self.assertNotIn("published", more)
        self.assertEqual((len(again["outlets"]), len(more["outlets"])), (2, 1), "last although more outlets have it")

    def test_a_copy_of_a_story_from_before_the_window_says_so(self):
        self.near, self.labels = {"Late": 0.9}, {("Base", "Late"): "same"}
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(40)))})
        self.tick({"b": ok(entry("Late", "https://b.org/1", hours_ago(1)))}, NOW)
        (s,) = self.build()["stories"]
        self.assertEqual((s["title"], s["first_reported"]), ("Late", {"day": hours_ago(40).date().isoformat(), "title": "Base"}))

    def test_other_desks_old_items_and_arxiv_stay_out(self):
        self.feeds["arxiv-cs.ai"] = {"url": "https://x.org/rss", "domain": "arxiv.org", "lang": "en", "streams": ["news"]}
        self.tick({"a": ok(entry("Mine", "https://a.org/1", hours_ago(2)), entry("Ancient", "https://a.org/2", hours_ago(300)),
                           entry("Undated on the first poll", "https://a.org/3")),
                   "s": ok(entry("Goal", "https://s.org/1", hours_ago(2))),
                   "arxiv-cs.ai": ok(entry("Paper", "https://x.org/1", hours_ago(2)))})
        self.assertEqual([s["title"] for s in self.build()["stories"]], ["Mine"])
        self.assertEqual([s["title"] for s in self.build("sports")["stories"]], ["Goal"])

    def test_what_does_not_fit_is_counted(self):
        self.tick({"a": ok(*[entry("T%d" % n, "https://a.org/%d" % n, hours_ago(1)) for n in range(builder.MAX_STORIES + 3)])})
        sheet = self.build()
        self.assertEqual((len(sheet["stories"]), sheet["left_out"]), (builder.MAX_STORIES, 3))

    def test_a_feed_not_read_lately_is_named(self):
        self.tick({"a": ok(entry("Mine", "https://a.org/1", hours_ago(2)))}, hours_ago(4))
        self.conn.execute("UPDATE feeds SET last_ok=? WHERE name='b'", (state.iso(NOW),))
        sheet = self.build()
        self.assertEqual((sheet["feeds_read"], sheet["feeds_unread"]), (["b"], ["a"]))

    def test_text_from_the_first_outlet_with_a_full_one(self):
        self.near, self.labels = {"Kopie": 0.9}, {("Base", "Kopie"): "same"}
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(9))), "b": ok(entry("Kopie", "https://b.org/1", hours_ago(5)))})
        self.pages = {"https://a.org/1": "Subscribe to read", "https://b.org/1": LONG}
        s = self.build()["stories"][0]
        self.assertEqual((s["text"], s["text_url"], s["text_cut"]), (LONG, "https://b.org/1", False))
        self.pages["https://a.org/1"] = LONG + "y" * builder.TEXT_CHARS
        s = self.build()["stories"][0]
        self.assertEqual((len(s["text"]), s["text_url"], s["text_cut"]), (builder.TEXT_CHARS, "https://a.org/1", True))

        self.pages = {"https://a.org/1": LONG, "https://b.org/1": LONG * 2}
        self.assertEqual(self.build()["stories"][0]["text_url"], "https://a.org/1", "a full text ends the search")
        self.pages = {"https://a.org/1": "a longer stub", "https://b.org/1": "stub"}
        self.assertEqual(self.build()["stories"][0]["text"], "a longer stub")

    def test_an_unreadable_page_costs_that_page_only(self):
        self.tick({"a": ok(entry("One", "https://a.org/1", hours_ago(1)), entry("Two", "https://a.org/2", hours_ago(2)))})

        def read(url):
            if url.endswith("1"):
                raise RuntimeError("broken")
            return LONG
        one, two = builder.build(self.conn, self.repo, self.feeds, "news", hours_ago(27), NOW, read=read)["stories"]
        self.assertNotIn("text", one)
        self.assertEqual(two["text"], LONG)

    def test_only_editions_about_to_start_get_a_sheet(self):
        os.makedirs(os.path.join(self.repo, "routines"))
        shutil.copy(os.path.join(os.path.dirname(TOOLS), "routines", "MANIFEST.md"), os.path.join(self.repo, "routines"))
        day = dt.datetime(2026, 12, 30, tzinfo=dt.timezone.utc)         # a Wednesday; News starts at 11:00 UTC
        self.assertEqual(builder.due(self.repo, self.feeds, day.replace(hour=8, minute=17)), [])
        self.assertEqual(builder.due(self.repo, self.feeds, day.replace(hour=10, minute=17)),
                         [("news", dt.datetime(2026, 12, 29, 8, 0, tzinfo=dt.timezone.utc))])
        self.assertEqual(builder.due(self.repo, self.feeds, day.replace(hour=11, minute=17)), [])
        out = os.path.join(self.repo, "out")
        builder.write_due(self.conn, self.repo, self.feeds, day.replace(hour=10, minute=17), out, read=lambda u: "")
        self.assertEqual(os.listdir(out), ["news.json"])


class ReadTest(DeskCase):
    def test_list_then_show(self):
        self.publish("2026-12-27", "news", id="p1", headline="Base", summary="", url="https://x.org/1")
        self.near, self.labels = {"Again": 0.9}, {("Base", "Again"): "same"}
        self.pages = {"https://a.org/2": LONG}
        self.tick({"a": ok(entry("Again", "https://a.org/1", hours_ago(3))),
                   "b": ok(entry("Neu", "https://a.org/2", hours_ago(2), summary="Was war"))})
        self.save(self.build())
        text = self.read("list")
        self.assertIn("[1] 2026-12-28 10:00 | world | Neu | b.org (de) | text", text)
        self.assertIn("| ALREADY PUBLISHED 2026-12-27: Base", text)
        self.assertLess(text.index("Neu"), text.index("Again"))
        self.assertEqual(text.count("| Again |"), 1)
        self.assertEqual(self.fetched, [], "listing reads no page")
        text = self.read("show", "1", "2", "9")
        self.assertIn(LONG, text)
        self.assertIn("https://a.org/1", text)
        self.assertIn("[9] is not in this sheet", text)
        self.assertEqual([(f["url"], f["method"], f["ok"]) for f in self.fetched], [("https://a.org/2", "desk", True)])

    def test_without_a_usable_sheet_it_says_so(self):
        self.assertIn("NO DESK SHEET", self.read("list"))
        path = self.save(self.build())
        self.assertNotIn("NO DESK SHEET", self.read("list", now=NOW + dt.timedelta(hours=reader.MAX_AGE_HOURS)))
        self.assertIn("NO DESK SHEET", self.read("list", now=NOW + dt.timedelta(hours=reader.MAX_AGE_HOURS + 1)))
        for broken in ("{", "[]", '{"built": "2026-12-28T12:00:00Z"}'):
            with open(path, "w") as fh:
                fh.write(broken)
            self.assertIn("NO DESK SHEET", self.read("list"), broken)

    def test_long_list_of_repeats_is_cut_and_counted(self):
        sheet = self.build()
        sheet["stories"] = [{"n": n, "title": "T%d" % n, "at": "2026-12-28T10:00:00Z", "topics": [], "summary": "",
                             "outlets": [], "published": {"day": "2026-12-27", "title": "P"}} for n in range(1, 41)]
        self.save(sheet)
        self.assertIn("Marked as repeats: 40, %d shown" % reader.MARKED_SHOWN, self.read("list"))
        self.assertIn("T40", self.read("list", "--all"))


if __name__ == "__main__":
    unittest.main()
