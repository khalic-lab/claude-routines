"""Spec tests for the desk sheet (tools/local/desk_sheet.py builds it, tools/desk.py reads it).

Contract: copies of a story are one entry with every outlet; a repeat is marked, never dropped; a story
of another desk is not listed; an item that came late, or is not settled, is listed; the text comes from the first outlet that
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
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_local_lane import NOW, TOOLS, LaneCase, entry, hours_ago, lane, ok, state  # noqa: E402

import desk_sheet as builder  # noqa: E402

_spec = importlib.util.spec_from_file_location("desk_reader", os.path.join(TOOLS, "desk.py"))
reader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(reader)

def open_text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


LONG = "x" * builder.ENOUGH_CHARS


class DeskCase(LaneCase):
    def setUp(self):
        super().setUp()
        self.feeds = {"a": {"url": "https://a.org/rss", "domain": "a.org", "lang": "en", "streams": ["news"]},
                      "b": {"url": "https://b.org/rss", "domain": "b.org", "lang": "de", "streams": ["news"]},
                      "s": {"url": "https://s.org/rss", "domain": "s.org", "lang": "en", "streams": ["science"]}}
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
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(40)))}, hours_ago(39))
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
        self.assertEqual([s["title"] for s in self.build("science")["stories"]], ["Goal"])

    def test_two_articles_of_one_outlet_are_both_there_and_count_once(self):
        self.near, self.labels = {"Second": 0.9}, {("Base", "Second"): "same"}
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(9)), entry("Second", "https://a.org/2", hours_ago(8)),
                           entry("Later", "https://a.org/3", hours_ago(1)))})
        later, base = self.build()["stories"]
        self.assertEqual([o["title"] for o in base["outlets"]], ["Base", "Second"])
        self.assertEqual(later["title"], "Later", "one outlet each, so the later one is first")

    def test_an_item_that_came_late_is_listed(self):
        self.tick({"a": ok()}, hours_ago(30))
        self.tick({"a": ok(entry("Dated before the window", "https://a.org/1", hours_ago(40)))}, hours_ago(1))
        (s,) = self.build()["stories"]
        self.assertEqual(s["title"], "Dated before the window")
        self.assertNotIn("first_reported", s)

    def test_an_unsettled_item_is_listed_as_not_checked(self):
        self.tick({"a": ok(entry("Open", "https://a.org/1", hours_ago(2)))})
        self.conn.execute("UPDATE items SET status=?", (state.PENDING,))
        self.assertEqual([(s["title"], s["unjudged"]) for s in self.build()["stories"]], [("Open", True)])

    def test_the_item_a_published_story_was_made_from_is_marked(self):
        self.near, self.labels = {"Kopie": 0.9}, {("Base", "Kopie"): "same"}
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(3))), "b": ok(entry("Kopie", "https://b.org/1", hours_ago(2)))})
        self.publish("2026-12-28", "news", id="p1", headline="Our words", summary="", url="https://a.org/1?utm_source=x")
        (s,) = self.build()["stories"]
        self.assertEqual((s["published"]["title"], len(s["outlets"])), ("Our words", 2))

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
        self.pages = {"https://a.org/1": "Please enable JavaScript", "https://b.org/1": "Subscribe"}
        self.assertNotIn("text", self.build()["stories"][0])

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
        day = dt.datetime(2026, 12, 30, tzinfo=dt.timezone.utc)         # a Wednesday; News starts at 04:30 UTC
        self.assertEqual(builder.due(self.repo, self.feeds, day.replace(hour=2, minute=17)), [])
        self.assertEqual(builder.due(self.repo, self.feeds, day.replace(hour=3, minute=17)),
                         [("news", dt.datetime(2026, 12, 29, 1, 30, tzinfo=dt.timezone.utc))])
        self.assertEqual(builder.due(self.repo, self.feeds, day.replace(hour=4, minute=37)), [])
        self.assertEqual(builder.due(self.repo, self.feeds, dt.datetime(2026, 12, 30, 15, 17, tzinfo=dt.timezone.utc)), [],
                         "Science starts at 16:00 UTC that Wednesday; its writer does not read a sheet yet")

    def test_a_sheet_is_built_for_exactly_the_writers_told_to_read_one(self):
        told = {f[:-3] for f in os.listdir(os.path.join(os.path.dirname(TOOLS), "routines"))
                if f.endswith(".md") and "tools/desk.py list" in open_text(os.path.join(os.path.dirname(TOOLS), "routines", f))}
        self.assertEqual(told, set(builder.DESKS))

    def test_a_due_edition_gets_its_file(self):
        os.makedirs(os.path.join(self.repo, "routines"))
        shutil.copy(os.path.join(os.path.dirname(TOOLS), "routines", "MANIFEST.md"), os.path.join(self.repo, "routines"))
        day = dt.datetime(2026, 12, 30, tzinfo=dt.timezone.utc)
        out = os.path.join(self.repo, "out")
        builder.write_due(self.conn, self.repo, self.feeds, day.replace(hour=3, minute=17), out, read=lambda u: "")
        self.assertEqual(os.listdir(out), ["news.json"])


    def test_one_desk_that_fails_does_not_cost_the_other(self):
        self.addCleanup(setattr, builder, "due", builder.due)
        self.addCleanup(setattr, builder, "build", builder.build)
        real, builder.due = builder.build, lambda *a: [("news", hours_ago(27)), ("science", hours_ago(27))]
        builder.build = lambda c, r, f, slug, *a: 1 / 0 if slug == "news" else real(c, r, f, slug, *a)
        out = os.path.join(self.repo, "out")
        builder.write_due(self.conn, self.repo, self.feeds, NOW, out, read=lambda u: "")
        self.assertEqual(os.listdir(out), ["science.json"])

    def test_the_installed_command_reaches_the_builder(self):
        """As the job starts it: a script with its own folder on the path, no help from this file."""
        feeds, out = os.path.join(self.repo, "feeds.yml"), os.path.join(self.repo, "out")
        with open(feeds, "w") as fh:
            fh.write("feeds:\n  x:\n    url: https://127.0.0.1:9/\n    domain: x.org\n    lang: en\n    streams:\n      - news\n")
        os.makedirs(os.path.join(self.repo, "routines"))
        with open(os.path.join(self.repo, "routines", "MANIFEST.md"), "w") as fh:
            fh.write("| News | `news.md` | `trig_1` | `* * * * *` (always) | `claude-x-1` | yes |\n")
        run = subprocess.run([sys.executable, os.path.join(TOOLS, "local", "lane.py"), "--db", os.path.join(self.repo, "l.db"),
                              "--repo", self.repo, "--feeds", feeds, "tick", "--desk", out], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(os.listdir(out), ["news.json"], run.stdout)


class ArticleTest(unittest.TestCase):
    PAGE = "<html><body><article><p>%s</p></article></body></html>" % ("word " * 400)

    def read(self, answers, address=lambda host, port: "93.184.216.34"):
        self.got = []

        def get(url, out, at):
            self.got.append(url)
            code, kind, rest = answers[url]
            if code == "200":
                with open(out, "w") as fh:
                    fh.write(rest)
            return code, kind, rest if code[0] == "3" else ""
        return builder.read_article("https://a.org/1", get=get, address=address)

    def test_reads_a_page_through_a_redirect(self):
        text = self.read({"https://a.org/1": ("301", "", "https://b.org/2"), "https://b.org/2": ("200", "text/html", self.PAGE)})
        self.assertEqual(text, ("word " * 400).strip())

    def test_nothing_from_a_pdf_an_error_or_a_loop(self):
        self.assertEqual(self.read({"https://a.org/1": ("200", "application/pdf", self.PAGE)}), "")
        self.assertEqual(self.read({"https://a.org/1": ("403", "text/html", "")}), "")
        self.assertEqual(self.read({"https://a.org/1": ("302", "", "https://a.org/1")}), "")
        self.assertEqual(self.read({"https://a.org/1": ("302", "", "file:///etc/passwd")}), "")
        self.assertEqual(self.read({"https://a.org/1": ("302", "", "ftp://b.org/1"),
                                    "ftp://b.org/1": ("200", "text/html", self.PAGE)}), "")

    def test_a_page_without_a_readable_body_gives_nothing(self):
        menu = "<html><body><nav>%s</nav></body></html>" % ("Menu entry " * 300)
        self.assertEqual(self.read({"https://a.org/1": ("200", "text/html", menu)}), "")

    def test_never_asks_a_machine_that_is_not_public(self):
        def address(host, port):
            return builder.public_address(host, port, resolve=lambda h, p, type: [
                (0, 0, 0, "", (a, p)) for a in {"a.org": ["93.184.216.34"], "in.org": ["93.184.216.34", "192.168.1.1"]}[h]])
        self.assertEqual(self.read({"https://a.org/1": ("302", "", "https://in.org/")}, address), "")
        self.assertEqual(self.got, ["https://a.org/1"])
        for bad in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "::1", "fe80::1%en0", "100.64.0.1", "::ffff:127.0.0.1"):
            self.assertIsNone(builder.public_address("x", 443, resolve=lambda *a, **k: [(0, 0, 0, "", (bad, 443))]), bad)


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
        for s in sheet["stories"]:
            del s["published"]
        sheet["stories"] *= 4
        self.save(sheet)
        self.assertIn("New or developing: 160, the %d most reported shown" % reader.NEW_SHOWN, self.read("list"))


if __name__ == "__main__":
    unittest.main()
