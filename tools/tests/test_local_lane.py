"""Spec tests for the local lane (tools/local/{lane,mech,state,judge}.py, tools/feeds.py entries).

Contract: a feed item is judged once, on first sight, whatever feed or GUID shows it again; an
item already old when first seen is history, not news; a shared URL, arXiv id or DOI settles
`same`, a shared title only when it is long and recent; two different papers are never a pair;
a refused feed is left alone for six hours; a feed that cannot be read costs that feed only.
The model is asked only about pairs at or above the cut-off, nearest first, three at most, and not
again after a `same`; whatever cannot be settled counts as new and says so; a model that is not
loaded is never asked. Two copies of a story are never each other's duplicate. No network, no embedder and no model here: all three are stubs.
"""
import datetime as dt
import fcntl
import http.client
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from unittest import mock

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "local"))
import feeds as feedreader  # noqa: E402
import judge  # noqa: E402
import lane  # noqa: E402
import mech  # noqa: E402
import state  # noqa: E402
import topics  # noqa: E402

NOW = dt.datetime(2026, 12, 28, 12, 0, tzinfo=dt.timezone.utc)


def hours_ago(h):
    return NOW - dt.timedelta(hours=h)


def entry(title, url="", date=None, guid="", summary="", announce=""):
    return {"title": title, "url": url, "date": date, "guid": guid, "summary": summary,
            "announce": announce}


def ok(*entries, **kw):
    return dict({"status": "200", "etag": '"e1"', "last_modified": None,
                 "entries": list(entries), "error": None}, **kw)


def answer(status, error=None):
    return {"status": status, "etag": None, "last_modified": None, "entries": None, "error": error}


class LaneCase(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.repo, "index", "stories"))
        self.conn = state.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.feeds = {"a": {"url": "https://a.org/rss", "domain": "a.org"},
                      "b": {"url": "https://b.org/rss", "domain": "b.org"}}
        self.calls = []
        self.near = {}          # title -> cosine to the title "Base"; anything else is unrelated
        self.embedded, self.asked, self.labels = [], [], {}
        self.sorted, self.topics = [], {}       # titles asked for topics, and the answers
        self._log, lane.log = lane.log, lambda msg: None
        self.addCleanup(setattr, lane, "log", self._log)

    def publish(self, date, slug, **rec):
        path = os.path.join(self.repo, "index", "stories", "%s-%s.jsonl" % (date, slug))
        rec = dict({"date": date, "stream": slug, "emb": lane.dedup.encode_vec([0.0] * 4)}, **rec)
        with open(path, "a") as fh:
            fh.write(json.dumps(rec) + "\n")

    def tick(self, answers, now=NOW):
        """answers: {feed name: response}; a feed left out has nothing new (304)."""
        by_url = {self.feeds[n]["url"]: r for n, r in answers.items()}

        def fetch(url, prior):
            self.calls.append((url, dict(prior)))
            return by_url.get(url) or answer("304")
        return lane.tick(self.conn, self.repo, self.feeds, now, fetch=fetch, embed=self.embed,
                         ask=self.ask, ask_topics=self.ask_topics, ready=self.ready)

    def ask_topics(self, item):
        self.sorted.append(item["title"])
        got = self.topics.get(item["title"], "world")
        return got if isinstance(got, judge.Verdict) else judge.Verdict(got, 0.5, "m", False, None)

    def embed(self, rows):
        """"Base" is the first axis; a near title leans on it by its cosine; each text has an axis
        of its own for the rest."""
        out = {}
        for ref, text in rows:
            self.embedded.append(ref)
            v = [0.0] * lane.embedder.DIM
            title = text.split(". ")[0]
            c = 1.0 if title == "Base" else self.near.get(title, 0.0)
            v[0], v[len(self.embedded)] = c, math.sqrt(1 - c * c)
            out[ref] = struct.pack("<%de" % len(v), *v)
        return out

    def ask(self, a, b):
        self.asked.append((a["title"], b["title"]))
        got = self.labels.get((a["title"], b["title"]), "different")
        return got if isinstance(got, judge.Verdict) else judge.Verdict(got, 1.0, "m", False, None)

    def ready(self):
        return True, None

    def rows(self):
        return {r["title"]: dict(r) for r in self.conn.execute("SELECT * FROM items")}


class SeenOnceTest(LaneCase):
    def test_an_item_shown_again_is_not_judged_again(self):
        e = entry("Storm hits the coast", "https://a.org/1", hours_ago(1), "g1")
        self.assertEqual(self.tick({"a": ok(e)}), {"new": 1})
        self.assertEqual(self.tick({"a": ok(e)}, NOW + dt.timedelta(hours=1)), {})

    def test_same_link_under_a_new_guid_title_or_feed_is_the_same_item(self):
        self.tick({"a": ok(entry("Storm hits", "https://a.org/1?utm_source=rss", hours_ago(1), "1#0"))})
        again = [entry("Storm hits: 3 hurt", "https://a.org/1", hours_ago(0), "1#1")]
        self.assertEqual(self.tick({"a": ok(*again), "b": ok(*again)}, NOW + dt.timedelta(hours=1)), {})

    def test_cross_listed_in_one_tick_is_stored_once(self):
        e = entry("A paper", "https://arxiv.org/abs/2612.01234", hours_ago(2))
        self.assertEqual(self.tick({"a": ok(e), "b": ok(dict(e))}), {"new": 1})

    def test_guid_is_only_unique_inside_one_site(self):
        self.tick({"a": ok(entry("First", "", hours_ago(1), "123")),
                   "b": ok(entry("Second", "", hours_ago(1), "123"))})
        self.assertEqual(set(self.rows()), {"First", "Second"})

    def test_old_item_in_a_slow_feed_stays_seen_past_the_retention(self):
        e = entry("Undated note", "https://a.org/note")
        self.tick({"a": ok(e)})
        later = NOW
        for _ in range(4):                      # 304s keep it seen, 100 days on
            later += dt.timedelta(days=25)
            self.tick({}, later)
        self.assertEqual(self.tick({"a": ok(e)}, later + dt.timedelta(days=1)), {})
        self.assertEqual(self.rows(), {})       # the row itself is gone, the key is not


    def test_a_guid_alone_makes_an_item_seen(self):
        self.tick({"a": ok(entry("One", "https://a.org/old-slug", hours_ago(1), "77"))})
        self.assertEqual(self.tick({"a": ok(entry("One", "https://a.org/new-slug", hours_ago(1), "77"))},
                                   NOW + dt.timedelta(hours=1)), {})

    def test_notices_on_one_page_are_different_items(self):
        self.tick({"a": ok(entry("Notice 1", "https://a.org/news#1", hours_ago(2), "n1"),
                           entry("Notice 2", "https://a.org/news#2", hours_ago(1), "n2"))})
        self.assertEqual({t: r["status"] for t, r in self.rows().items()},
                         {"Notice 1": state.NEW, "Notice 2": state.NEW})
        self.assertEqual(mech.url_key("https://a.org/x#xtor=RSS-1"), mech.url_key("https://a.org/x"))

    def test_an_entry_without_a_title_waits_for_one(self):
        self.tick({"a": ok(entry("", "https://a.org/1", hours_ago(1), "g"))})
        self.assertEqual(self.tick({"a": ok(entry("Now titled", "https://a.org/1", hours_ago(1), "g"))},
                                   NOW + dt.timedelta(hours=1)), {"new": 1})

    def test_keys_a_feed_stopped_showing_are_forgotten_after_60_days(self):
        gone, kept = entry("Gone", "https://a.org/1", hours_ago(1)), entry("Kept", "https://a.org/2", hours_ago(1))
        self.tick({"a": ok(gone, kept)})
        self.tick({"a": ok(kept)}, NOW + dt.timedelta(days=1))
        for days, left in ((59, 2), (62, 1)):
            self.tick({}, NOW + dt.timedelta(days=days))
            self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM seen").fetchone()[0], left, days)
        self.assertEqual(self.rows(), {})


    def test_a_link_or_guid_that_every_entry_carries_is_not_theirs(self):
        titles = ["One", "Two", "Three"]
        for name, batch in (("guid", [entry(t, "https://a.org/%s" % t, hours_ago(3 - n), "https://a.org/")
                                      for n, t in enumerate(titles)]),
                            ("link", [entry(t, "https://a.org/news", hours_ago(3 - n), "g%d" % n)
                                      for n, t in enumerate(titles)])):
            with self.subTest(name):
                self.setUp()
                self.assertEqual(self.tick({"a": ok(*batch)}), {"new": 3})
                self.assertEqual(self.tick({"a": ok(*batch)}, NOW + dt.timedelta(hours=1)), {})

    def test_one_link_under_two_headlines_is_one_item(self):
        self.assertEqual(self.tick({"a": ok(entry("One", "https://a.org/1", hours_ago(2), "g1"),
                                            entry("One, reworded", "https://a.org/1", hours_ago(1), "g2"))}), {"new": 1})


class StaleTest(LaneCase):
    def test_window_is_48_hours_or_the_feeds_own(self):
        self.feeds["b"]["window_hours"] = 168
        self.tick({"a": ok(entry("47", "https://a.org/1", hours_ago(47)), entry("49", "https://a.org/2", hours_ago(49))),
                   "b": ok(entry("167", "https://b.org/1", hours_ago(167)), entry("169", "https://b.org/2", hours_ago(169)))})
        self.assertEqual({t: r["status"] for t, r in self.rows().items()},
                         {"47": state.NEW, "49": state.STALE, "167": state.NEW, "169": state.STALE})

    def test_what_was_published_while_the_mac_slept_is_news(self):
        self.tick({"a": ok()})
        back = NOW + dt.timedelta(days=4)
        self.tick({"a": ok(entry("Early in the gap", "https://a.org/1", NOW + dt.timedelta(hours=20)),
                           entry("Long before it", "https://a.org/2", hours_ago(60)))}, back)
        self.assertEqual({t: r["status"] for t, r in self.rows().items()},
                         {"Early in the gap": state.NEW, "Long before it": state.STALE})

    def test_undated_items_are_history_on_the_first_poll_and_news_after(self):
        self.tick({"a": ok(entry("Was there", "https://a.org/1"))})
        self.tick({"a": ok(entry("Was there", "https://a.org/1"), entry("Appeared", "https://a.org/2"))},
                  NOW + dt.timedelta(hours=1))
        self.assertEqual({t: r["status"] for t, r in self.rows().items()},
                         {"Was there": state.STALE, "Appeared": state.NEW})

    def test_new_version_of_an_arxiv_paper_is_not_news(self):
        self.tick({"a": ok(entry("P", "https://arxiv.org/abs/2601.00001", hours_ago(1), announce="replace"),
                           entry("Q", "https://arxiv.org/abs/2612.00001", hours_ago(1), announce="cross"))})
        self.assertEqual([self.rows()[t]["status"] for t in "PQ"], [state.STALE, state.NEW])

    def test_a_date_in_the_future_counts_as_now(self):
        self.tick({"a": ok(entry("Ahead", "https://a.org/1", NOW + dt.timedelta(hours=9)))})
        self.assertEqual(self.rows()["Ahead"]["at"], state.iso(NOW))


    def test_what_was_published_while_the_feed_failed_is_news(self):
        gap = entry("In the gap", "https://a.org/new/1", NOW + dt.timedelta(hours=20))
        for status, moved in (("000", False), ("503", False), ("404", True)):
            with self.subTest(status=status, moved=moved):
                self.setUp()
                self.tick({"a": ok()})
                for h in range(7, 96, 7):
                    self.tick({"a": answer(status, error="x")}, NOW + dt.timedelta(hours=h))
                if moved:
                    self.feeds["a"]["url"] = "https://a.org/moved"
                self.tick({"a": ok(gap, entry("Undated", "https://a.org/new/2", None))}, NOW + dt.timedelta(hours=98))
                self.assertEqual({t: r["status"] for t, r in self.rows().items()},
                                 {"In the gap": state.NEW, "Undated": state.NEW})


class IdentityTest(LaneCase):
    def test_same_paper_behind_two_links_settles_without_the_model(self):
        self.tick({"a": ok(entry("Paper", "https://j.org/doi/10.1073/pnas.123?af=R", hours_ago(5))),
                   "b": ok(entry("Paper again", "https://b.org/9", hours_ago(1), "doi:10.1073/pnas.123"))})
        r = self.rows()
        self.assertEqual((r["Paper again"]["status"], r["Paper again"]["match"]),
                         (state.SAME, "i:%d" % r["Paper"]["id"]))
        self.assertEqual((r["Paper"]["status"], self.asked), (state.NEW, []))

    def test_citing_a_paper_or_sharing_a_title_asks_the_model_whatever_the_cosine(self):
        quake = "M 5.6 - 20 km S of Honmachi, Japan"
        cases = {"cited in the text": (entry("P", "https://arxiv.org/abs/2612.00001", hours_ago(5)),
                                       entry("Q", "https://b.org/1", hours_ago(1), summary="See arXiv:2612.00001.")),
                 "a comment on it": (entry("P", "https://arxiv.org/abs/2612.00001", hours_ago(5)),
                                     entry("Comment on arXiv:2612.00001", "https://b.org/1", hours_ago(1))),
                 "a formula title": (entry(quake, "https://a.org/1", hours_ago(20)),
                                     entry(quake, "https://a.org/2", hours_ago(1)))}
        for name, pair in cases.items():
            with self.subTest(name):
                self.setUp()
                self.tick({"a": ok(*pair)})
                self.assertEqual(self.asked, [(pair[0]["title"], pair[1]["title"])])
                self.assertEqual([r["status"] for r in self.conn.execute("SELECT status FROM items")],
                                 [state.NEW] * 2)

    def test_a_paper_about_another_paper_is_its_own_document(self):
        self.tick({"a": ok(entry("P", "https://arxiv.org/abs/2612.00001", hours_ago(5)),
                           entry("Comment on arXiv:2612.00001", "https://arxiv.org/abs/2612.09999", hours_ago(1)))})
        self.assertEqual({r["status"] for r in self.rows().values()}, {state.NEW})

    def test_a_stale_item_settles_by_link_only(self):
        old = entry("P v2", "https://arxiv.org/abs/2601.00001", hours_ago(3), announce="replace")
        self.tick({"a": ok(old), "b": ok(entry("Lab news", "https://b.org/1", hours_ago(1), "doi:10.48550/arXiv.2601.00001"))})
        self.assertEqual((self.rows()["Lab news"]["status"], self.asked), (state.NEW, [("P v2", "Lab news")]))

    def test_matches_a_published_story_by_url(self):
        self.publish("2026-12-27", "news", id="s1", headline="Cup final", url="https://www.a.org/cup/")
        self.tick({"a": ok(entry("Final: who won", "https://a.org/cup", hours_ago(3)))})
        self.assertEqual(self.rows()["Final: who won"]["match"], "s:s1")

    def test_a_title_counts_from_six_words_and_within_48_hours(self):
        six, five = "One two three four five six", "One two three four five"
        self.feeds["a"]["window_hours"] = 100
        for title, hours, asked in ((six, 47, 1), (six, 49, 0), (five, 1, 0)):
            with self.subTest(title=title, hours=hours):
                self.setUp()
                self.feeds["a"]["window_hours"] = 100
                self.tick({"a": ok(entry(title, "https://a.org/1", hours_ago(hours + 1)),
                                   entry(title.upper() + "!", "https://a.org/2", hours_ago(1)))})
                self.assertEqual(len(self.asked), asked)


class NeverEachOthersDuplicateTest(LaneCase):
    """The first copy of a story stays new, whatever its copies were settled as."""

    PAIR = (entry("Copy 1", "https://arxiv.org/abs/2612.00001", hours_ago(5)),
            entry("Copy 2", "https://b.org/1", hours_ago(1), "arXiv:2612.00001"))

    def test_when_both_arrive_in_one_tick(self):
        self.near = {"Copy 1": 0.99, "Copy 2": 0.99}
        self.labels = {("Copy 1", "Copy 2"): "same"}
        self.tick({"a": ok(self.PAIR[0]), "b": ok(self.PAIR[1])})
        r = self.rows()
        self.assertEqual((r["Copy 1"]["status"], r["Copy 2"]["status"]), (state.NEW, state.SAME))

    def test_when_the_first_was_left_over_from_the_tick_before(self):
        self.near = {"Copy 1": 0.99, "Copy 2": 0.99, "Slow": 0.9}
        slow = judge.Verdict("different", lane.MODEL_BUDGET + 1, "m", False, None)
        self.labels = {("Base", "Slow"): slow, ("Copy 1", "Copy 2"): "same"}
        self.tick({"a": ok(entry("Base", "https://a.org/b", hours_ago(9)), entry("Slow", "https://a.org/s", hours_ago(8)),
                           self.PAIR[0])})
        self.assertEqual(self.rows()["Copy 1"]["status"], state.PENDING)
        self.tick({"b": ok(self.PAIR[1])}, NOW + dt.timedelta(hours=1))
        r = self.rows()
        self.assertEqual((r["Copy 1"]["status"], r["Copy 2"]["status"]), (state.NEW, state.SAME))

    def test_when_the_copy_was_settled_while_the_first_still_waits(self):
        slow = judge.Verdict("different", lane.MODEL_BUDGET + 1, "m", False, None)
        self.near = {"Copy 1": 0.99, "Copy 2": 0.99, "Slow": 0.9}
        self.labels = {("Base", "Slow"): slow}
        self.tick({"a": ok(entry("Base", "https://a.org/b", hours_ago(9)), entry("Slow", "https://a.org/s", hours_ago(8)),
                           *self.PAIR)})
        r = self.rows()
        self.assertEqual((r["Copy 1"]["status"], r["Copy 2"]["status"]), (state.PENDING, state.SAME))
        self.tick({}, NOW + dt.timedelta(hours=1))
        self.assertEqual(self.rows()["Copy 1"]["status"], state.NEW)

    def test_a_chain_of_three(self):
        doc = "arXiv:2612.00001"
        slow = judge.Verdict("different", lane.MODEL_BUDGET + 1, "m", False, None)
        self.near = {"Slow": 0.9, "Middle": 0.9, "Late": 0.9, "Early": 0.9}
        self.labels = {("Base", "Slow"): slow, ("Early", "Middle"): "same", ("Middle", "Late"): "same"}
        self.tick({"a": ok(entry("Base", "https://a.org/b", hours_ago(20)), entry("Slow", "https://a.org/s", hours_ago(19)),
                           entry("Middle", "https://a.org/m", hours_ago(5), doc)),
                   "b": ok(entry("Late", "https://b.org/l", hours_ago(4), doc))})
        self.assertEqual([self.rows()[t]["status"] for t in ("Middle", "Late")], [state.PENDING, state.SAME])
        self.tick({"b": ok(entry("Early", "https://arxiv.org/abs/2612.00001", hours_ago(6)))}, NOW + dt.timedelta(hours=1))
        self.assertIn(state.NEW, [self.rows()[t]["status"] for t in ("Early", "Middle", "Late")])

    def test_a_copy_is_compared_with_once_its_original_is_settled(self):
        title = "Glacier in Greenland loses a third of its ice"
        self.labels = {(title, title + "!"): "same"}
        self.tick({"a": ok(entry("Paper", "https://arxiv.org/abs/2612.00001", hours_ago(5)),
                           entry(title, "https://a.org/c", hours_ago(4), "arXiv:2612.00001"),
                           entry(title + "!", "https://b.org/x", hours_ago(3)))})
        r = self.rows()
        self.assertEqual((r["Paper"]["status"], r[title]["status"], r[title + "!"]["status"]),
                         (state.NEW, state.SAME, state.SAME))
        self.assertEqual(self.asked, [(title, title + "!")])


class CompareTest(LaneCase):
    """Stages 2 and 3. "Base" is the earlier item in every case."""

    def second_tick(self, *entries, **kw):
        self.tick({"a": ok(entry("Base", "https://a.org/base", hours_ago(5)))})
        self.asked.clear()
        self.tick({"b": ok(*entries)}, NOW + dt.timedelta(hours=kw.get("after", 1)))
        return self.rows()

    def test_the_cut_off_is_0_62(self):
        self.near = {"Just under": 0.615, "Just over": 0.625}
        self.second_tick(entry("Just under", "https://b.org/1", hours_ago(2)),
                         entry("Just over", "https://b.org/2", hours_ago(1)))
        self.assertEqual(self.asked, [("Base", "Just over")])

    def test_history_is_30_days(self):
        self.near = {"Near": 0.9}
        for days, asked in ((29, 1), (31, 0)):
            with self.subTest(days):
                self.setUp()
                self.near = {"Near": 0.9}
                self.tick({"a": ok(entry("Base", "https://a.org/1", NOW - dt.timedelta(days=days)))})
                self.tick({"b": ok(entry("Near", "https://b.org/1", hours_ago(1)))}, NOW + dt.timedelta(hours=1))
                self.assertEqual(len(self.asked), asked)

    def test_a_model_stopped_halfway_is_not_asked_again(self):
        self.near = {"Near 1": 0.75, "Near 2": 0.75}
        self.feeds["a"]["topics"] = self.feeds["b"]["topics"] = ["world"]     # only the pairs ask for it
        states = [(True, None), (False, "stopped")]
        self.ready = lambda: states.pop(0) if len(states) > 1 else states[0]
        r = self.second_tick(entry("Near 1", "https://b.org/1", hours_ago(2)),
                             entry("Near 2", "https://b.org/2", hours_ago(1)))
        self.assertEqual((self.asked, r["Near 1"]["status"], r["Near 2"]["status"]), ([("Base", "Near 1")], state.NEW, state.PENDING))

    def test_nothing_close_is_new_without_the_model(self):
        self.near = {"Far": 0.61}
        r = self.second_tick(entry("Far", "https://b.org/1", hours_ago(1)))["Far"]
        self.assertEqual((r["status"], r["stage"], r["unjudged"]), (state.NEW, "embeddings", 0))
        self.assertEqual(self.asked, [])
        self.assertAlmostEqual(r["score"], 0.61, places=2)

    def test_close_pair_takes_the_models_label(self):
        for label in ("same", "development"):
            with self.subTest(label):
                self.setUp()
                self.near, self.labels = {"Near": 0.8}, {("Base", "Near"): label}
                r = self.second_tick(entry("Near", "https://b.org/1", hours_ago(1)))
                self.assertEqual((r["Near"]["status"], r["Near"]["stage"]), (label, "model"))
                self.assertEqual(r["Near"]["match"], "i:%d" % r["Base"]["id"])

    def test_different_from_all_is_new_and_judged(self):
        self.near = {"Near": 0.8}
        r = self.second_tick(entry("Near", "https://b.org/1", hours_ago(1)))["Near"]
        self.assertEqual((r["status"], r["stage"], r["unjudged"]), (state.NEW, "model", 0))

    def test_asks_nearest_first_three_at_most_and_stops_at_same(self):
        for n, c in enumerate((0.75, 0.95, 0.85, 0.80)):
            self.near["Old %d" % n] = c
        olds = [entry("Old %d" % n, "https://a.org/%d" % n, hours_ago(9 - n)) for n in range(4)]
        self.tick({"a": ok(*olds)})
        self.asked.clear()
        self.labels = {("Old 2", "Base"): "same"}
        self.tick({"b": ok(entry("Base", "https://b.org/1", hours_ago(1)))}, NOW + dt.timedelta(hours=1))
        self.assertEqual(self.asked, [("Old 1", "Base"), ("Old 2", "Base")])
        self.labels = {}
        self.setUp()
        self.near = {"Old %d" % n: c for n, c in enumerate((0.75, 0.95, 0.85, 0.80))}
        self.tick({"a": ok(*olds)})
        self.asked.clear()
        self.tick({"b": ok(entry("Base", "https://b.org/1", hours_ago(1)))}, NOW + dt.timedelta(hours=1))
        self.assertEqual([a for a, _ in self.asked], ["Old 1", "Old 2", "Old 3"])

    def test_the_older_item_is_a_even_when_it_arrives_later(self):
        self.near = {"Late arrival": 0.9}
        self.second_tick(entry("Late arrival", "https://b.org/1", hours_ago(30)))
        self.assertEqual(self.asked, [("Late arrival", "Base")])

    def test_items_of_one_tick_are_compared_with_each_other(self):
        self.near, self.labels = {"Near": 0.8}, {("Base", "Near"): "same"}
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(5))),
                   "b": ok(entry("Near", "https://b.org/1", hours_ago(1)))})
        self.assertEqual(self.rows()["Near"]["status"], state.SAME)

    def test_two_different_papers_are_never_asked_about(self):
        self.near = {"Near": 0.99}
        self.tick({"a": ok(entry("Base", "https://arxiv.org/abs/2612.00001", hours_ago(5))),
                   "b": ok(entry("Near", "https://arxiv.org/abs/2612.00002", hours_ago(1)))})
        self.assertEqual((self.asked, self.rows()["Near"]["status"]), ([], state.NEW))

    def test_stale_items_and_published_stories_are_history_to_compare_with(self):
        self.near = {"Close to stale": 0.8, "Close to story": 0.8}
        self.publish("2026-12-20", "news", id="s1", headline="Base", summary="", url="https://x.org/1")
        self.tick({"a": ok(entry("Close to story", "https://a.org/1", hours_ago(300)))})
        self.asked.clear()
        self.tick({"b": ok(entry("Base", "https://b.org/1", hours_ago(1)))}, NOW + dt.timedelta(hours=1))
        self.assertEqual({a for a, _ in self.asked}, {"Base", "Close to story"})

    def test_a_model_that_is_not_loaded_is_not_asked(self):
        self.near, self.ready = {"Near": 0.8}, lambda: (False, "stopped")
        r = self.second_tick(entry("Near", "https://b.org/1", hours_ago(1)))["Near"]
        self.assertEqual((self.asked, r["status"]), ([], state.PENDING))
        self.ready = lambda: (True, None)
        self.tick({}, NOW + dt.timedelta(hours=2))
        self.assertEqual((self.asked, self.rows()["Near"]["status"]), ([("Base", "Near")], state.NEW))

    def test_after_the_model_goes_down_nothing_more_is_asked(self):
        self.near = {"Near 1": 0.75, "Near 2": 0.75}
        self.labels = {("Base", "Near 1"): judge.Verdict(None, 1.0, None, True, "refused")}
        r = self.second_tick(entry("Near 1", "https://b.org/1", hours_ago(2)),
                             entry("Near 2", "https://b.org/2", hours_ago(1)))
        self.assertEqual(self.asked, [("Base", "Near 1")])
        self.assertEqual([r[t]["status"] for t in ("Near 1", "Near 2")], [state.PENDING] * 2)

    def test_an_item_that_fails_every_time_does_not_hold_up_the_others(self):
        self.near = {"Near 1": 0.75, "Near 2": 0.75}
        self.labels = {("Base", "Near 1"): judge.Verdict(None, 1.0, None, True, "timed out")}
        self.second_tick(entry("Near 1", "https://b.org/1", hours_ago(2)), entry("Near 2", "https://b.org/2", hours_ago(1)))
        self.tick({}, NOW + dt.timedelta(hours=2))
        self.assertEqual(self.rows()["Near 2"]["status"], state.PENDING)
        self.tick({}, NOW + dt.timedelta(hours=3))
        r = self.rows()
        self.assertEqual([(r[t]["status"], r[t]["unjudged"]) for t in ("Near 1", "Near 2")], [(state.NEW, 1), (state.NEW, 0)])

    def test_an_unsettled_pair_does_not_hide_a_settled_one(self):
        self.near = {"Old 1": 0.9, "Old 2": 0.8}
        self.tick({"a": ok(entry("Old 1", "https://a.org/1", hours_ago(6)),
                           entry("Old 2", "https://a.org/2", hours_ago(5)))})
        self.labels = {("Old 1", "Base"): judge.Verdict(None, 1.0, "m", False, "no label"),
                       ("Old 2", "Base"): "development"}
        self.tick({"b": ok(entry("Base", "https://b.org/1", hours_ago(1)))}, NOW + dt.timedelta(hours=1))
        r = self.rows()["Base"]
        self.assertEqual((r["status"], r["unjudged"]), (state.DEVELOPMENT, 0))

    def test_same_with_one_neighbour_beats_development_with_a_nearer_one(self):
        self.near = {"Old 1": 0.9, "Old 2": 0.8}
        self.tick({"a": ok(entry("Old 1", "https://a.org/1", hours_ago(6)),
                           entry("Old 2", "https://a.org/2", hours_ago(5)))})
        self.labels = {("Old 1", "Base"): "development", ("Old 2", "Base"): "same"}
        self.tick({"b": ok(entry("Base", "https://b.org/1", hours_ago(1)))}, NOW + dt.timedelta(hours=1))
        r = self.rows()
        self.assertEqual((r["Base"]["status"], r["Base"]["match"]), (state.SAME, "i:%d" % r["Old 2"]["id"]))

    def test_without_an_embedder_the_items_wait(self):
        def broken(rows):
            raise RuntimeError("no uv")
        self.embed = broken
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.assertEqual(self.rows()["Base"]["status"], state.PENDING)
        del self.embed
        self.tick({}, NOW + dt.timedelta(hours=1))
        self.assertEqual((self.rows()["Base"]["status"], self.rows()["Base"]["unjudged"]), (state.NEW, 0))

    def test_what_exceeds_the_model_budget_waits_for_the_next_tick(self):
        self.near = {"Near 1": 0.75, "Near 2": 0.75}
        self.labels = {("Base", "Near 1"): judge.Verdict("same", lane.MODEL_BUDGET + 1, "m", False, None)}
        r = self.second_tick(entry("Near 1", "https://b.org/1", hours_ago(2)),
                             entry("Near 2", "https://b.org/2", hours_ago(1)))
        self.assertEqual([r[t]["status"] for t in ("Near 1", "Near 2")], [state.SAME, state.PENDING])
        self.tick({}, NOW + dt.timedelta(hours=2))
        self.assertEqual(self.rows()["Near 2"]["status"], state.NEW)

    def test_the_budget_also_stops_between_the_pairs_of_one_item(self):
        self.near = {"Old 1": 0.9, "Old 2": 0.8}
        self.tick({"a": ok(entry("Old 1", "https://a.org/1", hours_ago(6)),
                           entry("Old 2", "https://a.org/2", hours_ago(5)))})
        self.asked.clear()
        self.labels = {("Old 1", "Base"): judge.Verdict("development", lane.MODEL_BUDGET + 1, "m", False, None)}
        self.tick({"b": ok(entry("Base", "https://b.org/1", hours_ago(1)))}, NOW + dt.timedelta(hours=1))
        self.assertEqual((self.asked, self.rows()["Base"]["status"]), ([("Old 1", "Base")], state.PENDING))

    def test_a_daytime_tick_only_gathers_and_the_night_settles(self):
        self.near, self.labels = {"Near": 0.9}, {("Base", "Near"): "same"}
        by_url = {"https://a.org/rss": ok(entry("Base", "https://a.org/1", hours_ago(3)), entry("Near", "https://a.org/2", hours_ago(2)),
                                         entry("Old", "https://a.org/3", hours_ago(300)))}
        got = dict(embed=self.embed, ask=self.ask, ask_topics=self.ask_topics, ready=self.ready)
        lane.tick(self.conn, self.repo, self.feeds, NOW, fetch=lambda u, p: by_url.get(u, answer("304")), models=False, **got)
        self.assertEqual((self.embedded, self.asked, self.sorted), ([], [], []))
        self.assertEqual({t: r["status"] for t, r in self.rows().items()},
                         {"Base": state.PENDING, "Near": state.PENDING, "Old": state.STALE})
        self.tick({}, NOW + dt.timedelta(hours=14))
        self.assertEqual({t: r["status"] for t, r in self.rows().items()},
                         {"Base": state.NEW, "Near": state.SAME, "Old": state.STALE})

    def test_hours(self):
        self.assertEqual([h for h in range(24) if lane.in_hours("1-6", h)], [1, 2, 3, 4, 5])
        self.assertEqual([h for h in range(24) if lane.in_hours("22-2", h)], [0, 1, 22, 23])
        self.assertTrue(lane.in_hours(None, 12))

    def test_a_killed_tick_keeps_what_it_settled_and_resumes(self):
        path = os.path.join(self.repo, "lane.db")
        self.conn = state.connect(path)
        self.addCleanup(lambda: self.conn.close())
        self.near = {"Near 1": 0.75, "Near 2": 0.75}
        asked, ask = [], self.ask

        def killed(a, b):
            asked.append(b["title"])
            if b["title"] == "Near 2" and len(asked) == 2:
                raise KeyboardInterrupt
            return ask(a, b)
        self.ask = killed
        batch = ok(entry("Base", "https://a.org/1", hours_ago(5)), entry("Near 1", "https://a.org/2", hours_ago(2)),
                   entry("Near 2", "https://a.org/3", hours_ago(1)))
        with self.assertRaises(KeyboardInterrupt):
            self.tick({"a": batch})
        self.conn.close()                       # what a kill leaves: only what was committed
        self.conn = state.connect(path)
        self.assertEqual([self.rows()[t]["status"] for t in ("Base", "Near 1", "Near 2")],
                         [state.NEW, state.NEW, state.PENDING])
        self.tick({"a": batch}, NOW + dt.timedelta(hours=1))
        self.assertEqual((self.rows()["Near 2"]["status"], asked), (state.NEW, ["Near 1", "Near 2", "Near 2"]))

    def test_a_tick_killed_before_its_items_are_saved_reads_the_feed_again(self):
        # Saving the validators first would turn the next answer into a 304 and lose the items.
        path = os.path.join(self.repo, "lane.db")
        self.conn = state.connect(path)
        self.addCleanup(lambda: self.conn.close())
        for step in ("ingest", "published_stories"):
            with self.subTest(step):
                real = getattr(lane, step)

                def killed(*a, **kw):
                    raise KeyboardInterrupt
                setattr(lane, step, killed)
                try:
                    with self.assertRaises(KeyboardInterrupt):
                        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
                finally:
                    setattr(lane, step, real)
                self.conn.close()
                self.conn = state.connect(path)
                saved = self.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
                asks_again = not self.conn.execute("SELECT 1 FROM feeds WHERE etag IS NOT NULL").fetchone()
                self.assertTrue(saved or asks_again)

    def test_a_vector_is_computed_once(self):
        self.second_tick(entry("Other", "https://b.org/1", hours_ago(1)))
        self.assertEqual(len(self.embedded), len(set(self.embedded)))

    def test_every_pair_judged_is_on_record(self):
        self.near, self.labels = {"Near": 0.8}, {("Base", "Near"): "development"}
        self.second_tick(entry("Near", "https://b.org/1", hours_ago(1)))
        d = [dict(r) for r in self.conn.execute("SELECT * FROM decisions")]
        self.assertEqual([(x["label"], x["model"]) for x in d], [("development", "m")])


class TopicStageTest(LaneCase):
    def topics_of(self):
        return {t: r["topics"] for t, r in self.rows().items()}

    def test_a_single_topic_feed_settles_it_without_the_model(self):
        self.feeds["a"]["topics"] = ["sports"]
        self.topics = {"Vote": "politics,economy"}
        self.tick({"a": ok(entry("Match", "https://a.org/1", hours_ago(2))),
                   "b": ok(entry("Vote", "https://b.org/1", hours_ago(1)))})
        self.assertEqual((self.topics_of(), self.sorted), ({"Match": "sports", "Vote": "politics,economy"}, ["Vote"]))

    def test_only_new_and_development_items_are_sorted(self):
        self.near = {"Again": 0.9, "Next": 0.8}
        self.labels = {("Base", "Again"): "same", ("Base", "Next"): "development"}
        self.tick({"a": ok(entry("Old", "https://a.org/0", hours_ago(90)), entry("Base", "https://a.org/1", hours_ago(5)),
                           entry("Again", "https://a.org/2", hours_ago(4)), entry("Next", "https://a.org/3", hours_ago(3)))})
        self.assertEqual(self.topics_of(), {"Old": None, "Base": "world", "Again": None, "Next": "world"})

    def test_an_item_is_asked_about_once_even_without_a_usable_answer(self):
        self.topics = {"Odd": judge.Verdict(None, 1.0, "m", False, "no topic in the answer")}
        self.tick({"a": ok(entry("Odd", "https://a.org/1", hours_ago(2)), entry("Fine", "https://a.org/2", hours_ago(1)))})
        self.tick({}, NOW + dt.timedelta(hours=1))
        self.assertEqual((self.topics_of(), self.sorted), ({"Odd": "", "Fine": "world"}, ["Fine", "Odd"]))

    def test_a_model_that_stops_leaves_the_rest_for_the_next_tick(self):
        batch = ok(entry("One", "https://a.org/1", hours_ago(2)), entry("Two", "https://a.org/2", hours_ago(1)))
        self.topics = {"Two": judge.Verdict(None, 0.1, None, True, "refused")}
        self.ready = lambda: (not self.sorted, "stopped")
        self.tick({"a": batch})
        self.ready = lambda: (True, None)
        self.assertEqual((self.topics_of(), self.sorted), ({"One": None, "Two": None}, ["Two"]))
        self.topics = {}
        self.tick({}, NOW + dt.timedelta(hours=1))
        self.assertEqual(self.topics_of(), {"One": "world", "Two": "world"})

    def test_a_model_that_is_not_loaded_is_not_asked(self):
        self.ready = lambda: (False, "stopped")
        self.feeds["b"]["topics"] = ["science"]
        self.tick({"a": ok(entry("One", "https://a.org/1", hours_ago(2))), "b": ok(entry("Two", "https://b.org/1", hours_ago(1)))})
        self.assertEqual((self.topics_of(), self.sorted), ({"One": None, "Two": "science"}, []))

    def test_the_time_spent_on_duplicates_counts_against_the_same_budget(self):
        self.near = {"Near": 0.8}
        self.labels = {("Base", "Near"): judge.Verdict("different", lane.MODEL_BUDGET + 1, "m", False, None)}
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(2)), entry("Near", "https://a.org/2", hours_ago(1)))})
        self.assertEqual(self.sorted, [])
        self.tick({}, NOW + dt.timedelta(hours=1))
        self.assertEqual(self.topics_of(), {"Base": "world", "Near": "world"})

    def test_an_item_the_model_chokes_on_does_not_block_the_older_ones(self):
        choke = judge.Verdict(None, 1.0, None, True, "timed out")
        batch = ok(*[entry(t, "https://a.org/" + t, hours_ago(n + 1)) for n, t in enumerate(("Bad", "Fine", "Worse", "Worst", "Last"))])
        self.topics = {"Bad": choke, "Worse": choke, "Worst": choke}
        self.tick({"a": batch})
        self.assertEqual(self.topics_of(), {"Bad": "", "Fine": "world", "Worse": "", "Worst": None, "Last": None})

    def test_the_model_is_checked_before_each_question(self):
        self.ready = lambda: (len(self.sorted) < 1, "stopped")
        self.tick({"a": ok(entry("One", "https://a.org/1", hours_ago(2)), entry("Two", "https://a.org/2", hours_ago(1)))})
        self.assertEqual((self.topics_of(), self.sorted), ({"One": None, "Two": "world"}, ["Two"]))

    def test_a_killed_tick_keeps_the_topics_it_had(self):
        path = os.path.join(self.repo, "lane.db")
        self.conn = state.connect(path)
        self.addCleanup(lambda: self.conn.close())
        real = self.ask_topics

        def killed(item):
            if self.sorted:
                raise KeyboardInterrupt
            return real(item)
        self.ask_topics = killed
        with self.assertRaises(KeyboardInterrupt):
            self.tick({"a": ok(entry("One", "https://a.org/1", hours_ago(2)), entry("Two", "https://a.org/2", hours_ago(1)))})
        self.conn.close()
        self.conn = state.connect(path)
        self.assertEqual(self.topics_of(), {"One": None, "Two": "world"})

    def test_the_budget_stops_between_items(self):
        self.topics = {"Two": judge.Verdict("tech", lane.MODEL_BUDGET + 1, "m", False, None)}
        self.tick({"a": ok(entry("One", "https://a.org/1", hours_ago(2)), entry("Two", "https://a.org/2", hours_ago(1)))})
        self.assertEqual(self.topics_of(), {"One": None, "Two": "tech"})

    def test_after_two_days_an_item_stays_without(self):
        self.ready = lambda: (False, "stopped")
        self.tick({"a": ok(entry("One", "https://a.org/1", hours_ago(1)))})
        self.ready = lambda: (True, None)
        self.tick({}, NOW + dt.timedelta(hours=49))
        self.assertEqual(self.sorted, [])
        self.tick({}, NOW + dt.timedelta(hours=47))
        self.assertEqual(self.sorted, ["One"])

    def test_a_state_file_from_before_topics_gains_the_column(self):
        path = os.path.join(self.repo, "old.db")
        old = state.connect(path)
        old.execute("ALTER TABLE items DROP COLUMN topics")
        old.execute("INSERT INTO items (feed, title, first_seen, at, status) VALUES ('a','T','x','x','new')")
        old.commit()
        old.close()
        for _ in range(2):
            conn = state.connect(path)
            self.assertEqual([tuple(r) for r in conn.execute("SELECT title, topics FROM items")], [("T", None)])
            conn.close()


class TopicQuestionTest(unittest.TestCase):
    ITEM = {"domain": "a.org", "title": "T", "summary": "x" * 900}

    def ask(self, *answers):
        self.sent, left = [], list(answers)

        def post(body):
            self.sent.append(body)
            got = left.pop(0)
            if isinstance(got, Exception):
                raise got
            return {"model": "m", "choices": [{"message": {"content": got}}]}
        return topics.ask(self.ITEM, post=post)

    def test_one_quick_question(self):
        v = self.ask('{"topics":["health","science"]}')
        self.assertEqual((v.label, v.down, len(self.sent)), ("health,science", False, 1))
        b = self.sent[0]
        self.assertEqual((b["temperature"], b["max_tokens"], b["chat_template_kwargs"]), (0, 40, {"enable_thinking": False}))
        self.assertEqual(b["messages"][1]["content"], "(a.org) T\n" + "x" * 500)

    def test_no_topic_in_the_answer_is_asked_again_with_reasoning(self):
        v = self.ask("**Analysis:** this is", 'So {"topics":["science"]}')
        self.assertEqual((v.label, len(self.sent), self.sent[1]["max_tokens"]), ("science", 2, 2000))
        self.assertNotIn("chat_template_kwargs", self.sent[1])
        v = self.ask("nothing", "nothing")
        self.assertEqual((v.label, v.down), (None, False))

    def test_a_refused_connection_says_the_model_is_down(self):
        v = self.ask(ConnectionRefusedError("refused"))
        self.assertEqual((v.label, v.down, len(self.sent)), (None, True, 1))
        for code, down in ((503, True), (400, False)):
            v = self.ask(urllib.error.HTTPError("u", code, "x", {}, None))
            self.assertEqual((v.label, v.down, len(self.sent)), (None, down, 1))

    def test_what_counts_as_an_answer(self):
        for text, want in (('{"topics":["tech","finance"]}', ["tech"]), ('{"topics":["finance"]}', []),
                           ('{"topics":["tech","tech","health","world"]}', ["tech", "health"]), ('{"topics":"tech"}', []),
                           ('{"topics":["tech"]} {"x":1}', ["tech"]), (None, []), ('{"topics":[["tech"], 3]}', [])):
            with self.subTest(text):
                self.assertEqual(topics.parse(text), want)

    def test_the_vocabulary_is_the_sites_and_the_prompts(self):
        import build_stories_feed
        self.assertEqual(set(topics.TOPICS), set(build_stories_feed.TOPICS) | {"sports"}, "a label to leave sport out by, not a beat")
        for t in topics.TOPICS:
            self.assertIn("\n- " + t, topics.SYSTEM)


class ReportTest(LaneCase):
    def build(self, day="2026-12-28"):
        import report
        d = dt.date.fromisoformat(day)
        return report.build(self.conn, lane.published_stories(self.repo, NOW), d, d)

    def test_same_is_listed_with_both_titles(self):
        self.near, self.labels = {"Near": 0.8}, {("Base", "Near"): "same"}
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(5))),
                   "b": ok(entry("Near", "https://b.org/1", hours_ago(1)))})
        text = self.build()
        self.assertIn("Called `same` (1)", text)
        self.assertIn("] Near\n      = [a 2026-12-28 07:00] Base  (cosine 0.80, model)", text)

    def test_a_published_story_the_lane_called_same_is_flagged(self):
        self.near, self.labels = {"Near": 0.8}, {("Base", "Near"): "same"}
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(5))),
                   "b": ok(entry("Near", "https://b.org/1", hours_ago(1)))})
        self.publish("2026-12-28", "news", id="s1", headline="Near, as published", url="https://b.org/1")
        text = self.build()
        self.assertIn("Published stories: 1, of which the lane had the same document for 1.", text)
        self.assertIn("Published, but `same` or `stale` in the lane (1):\n  - Near, as published", text)

    def test_an_item_matching_a_story_published_before_it_is_not_flagged(self):
        self.publish("2026-12-28", "news", id="s1", headline="First", url="https://a.org/1")
        self.tick({"a": ok(entry("Second", "https://a.org/1", hours_ago(1)))})
        self.assertIn("in the lane (0):", self.build())

    def test_a_published_story_the_lane_called_stale_is_flagged(self):
        self.tick({"a": ok(entry("Old", "https://a.org/1", hours_ago(90)))})
        self.publish("2026-12-28", "news", id="s1", headline="Old, published", url="https://a.org/1")
        self.assertIn("in the lane (1):\n  - Old, published\n      stale: older than 48 h", self.build())

    def test_a_story_is_lost_only_when_every_copy_of_its_document_was_dropped(self):
        self.near, self.labels = {"Near": 0.8}, {("Base", "Near"): "same"}
        paper = "https://arxiv.org/abs/2612.00001"
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(5)), entry("Near", paper, hours_ago(4))),
                   "b": ok(entry("Comment on arXiv:2612.00001", "https://b.org/1", hours_ago(1)))})
        self.publish("2026-12-28", "news", id="s1", headline="The paper", url=paper)
        self.assertEqual(self.rows()["Comment on arXiv:2612.00001"]["status"], state.NEW)
        self.assertIn("in the lane (1):\n  - The paper", self.build())     # the comment is another document
        self.conn.execute("UPDATE items SET status='new' WHERE title='Near'")
        self.assertIn("in the lane (0):", self.build())

    def test_it_says_when_the_published_stories_are_not_up_to_date(self):
        self.publish("2026-12-26", "news", id="s1", headline="Older", url="https://x.org/1")
        self.assertIn("newest 2026-12-26\nWARNING: none from the last day", self.build())
        self.publish("2026-12-28", "news", id="s2", headline="Today", url="https://x.org/2")
        self.assertNotIn("WARNING", self.build())

    def test_two_weeks_reach_back_to_the_oldest_story_an_item_was_compared_with(self):
        self.publish("2026-12-01", "news", id="s1", headline="Weeks ago", url="https://a.org/1")
        path, said = os.path.join(self.repo, "lane.db"), []
        self.conn = state.connect(path)
        self.addCleanup(lambda: self.conn.close())
        self.tick({"a": ok(entry("Again", "https://a.org/1", hours_ago(1)))})
        lane.log = said.append
        lane.main(["--db", path, "--repo", self.repo, "report", "--day", "2027-01-10", "--days", "14"])
        self.assertIn("= [published 2026-12-01] Weeks ago", said[-1])

    def test_a_document_without_topics_is_counted_apart(self):
        self.ready = lambda: (False, "stopped")
        self.tick({"a": ok(entry("One", "https://a.org/1", hours_ago(1)))})
        self.publish("2026-12-28", "news", id="s1", headline="One, published", url="https://a.org/1", topics=["world"])
        self.assertIn("0 of 0 share one with the writer's; 1 more got none", self.build())

    def test_topics_are_counted_and_compared_with_the_writers(self):
        self.topics = {"One": "politics,world", "Two": "tech", "Three": judge.Verdict(None, 1, "m", False, "x")}
        self.tick({"a": ok(entry("One", "https://a.org/1", hours_ago(3)), entry("Two", "https://a.org/2", hours_ago(2)),
                           entry("Three", "https://a.org/3", hours_ago(1)))})
        self.publish("2026-12-28", "news", id="s1", headline="One, published", url="https://a.org/1", topics=["world"])
        self.publish("2026-12-28", "news", id="s0", headline="Untagged by the writer", url="https://a.org/1")
        self.publish("2026-12-28", "news", id="s2", headline="Two, published", url="https://a.org/2", topics=["ai-ml"])
        text = self.build()
        self.assertIn("Topics of the 3 fresh items, the main one: no answer 1, politics 1, tech 1", text)
        self.assertIn("Topics on the same document: 1 of 2 share one with the writer's; 0 more got none from the lane.\n  - Two, published\n"
                      "      writer: ai-ml; lane: tech", text)

    def test_another_day_is_not_counted(self):
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.assertIn("Items first seen: 0", self.build("2026-12-27"))


class JudgeTest(unittest.TestCase):
    A = {"day": "2026-12-27", "title": "A", "summary": "x" * 900}
    B = {"day": "2026-12-28", "title": "B", "summary": ""}

    @staticmethod
    def reply(text, finish="stop"):
        return {"model": "real-id", "choices": [{"message": {"content": text}, "finish_reason": finish}]}

    def test_label_and_the_real_model_id_come_back(self):
        v = judge.ask(self.A, self.B, post=lambda body: self.reply('Sure. {"label": "same"}'))
        self.assertEqual((v.label, v.model, v.down), ("same", "real-id", False))

    def test_an_answer_cut_off_halfway_means_the_model_is_down(self):
        class Cut:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, *a): raise http.client.IncompleteRead(b"{")
        with mock.patch("urllib.request.OpenerDirector.open", return_value=Cut()):
            self.assertEqual((judge.ask(self.A, self.B).label, judge.ask(self.A, self.B).down), (None, True))
            self.assertTrue(topics.ask({"domain": "a.org", "title": "T", "summary": ""}).down)
            self.assertEqual((judge.confirms(self.A, self.B)[0], judge.ready()[0]), (None, False))

    def test_same_needs_the_quick_answer_to_agree(self):
        for quick, want in (("same", "same"), ("development", "development"), ("different", "development"),
                            (None, "development")):
            with self.subTest(quick):
                bodies = []

                def post(body):
                    bodies.append(body)
                    if "chat_template_kwargs" not in body:
                        return self.reply('{"label":"same"}')
                    if quick is None:
                        raise ConnectionRefusedError("refused")
                    return self.reply('{"label":"%s"}' % quick)
                v = judge.ask(self.A, self.B, post=post)
                self.assertEqual((v.label, len(bodies)), (want, 2))
                self.assertEqual((bodies[1]["chat_template_kwargs"], bodies[1]["temperature"]), ({"enable_thinking": False}, 0))
                self.assertEqual(bool(v.note), want != "same")

    def test_other_labels_take_one_question(self):
        bodies = []
        judge.ask(self.A, self.B, post=lambda b: bodies.append(b) or self.reply('{"label":"development"}'))
        self.assertEqual(len(bodies), 1)

    def test_a_cut_off_answer_is_asked_again_with_more_room(self):
        budgets = []

        def post(body):
            budgets.append(body["max_tokens"])
            return self.reply("", "length") if len(budgets) == 1 else self.reply('{"label":"different"}')
        self.assertEqual(judge.ask(self.A, self.B, post=post).label, "different")
        self.assertEqual(budgets, [2000, 4000])

    def test_the_question_as_sent(self):
        sent = []
        judge.ask(self.A, self.B, post=lambda body: sent.append(body) or self.reply('{"label":"same"}'))
        self.assertEqual((sent[0]["temperature"], sent[0]["model"]), (0, "resident"))
        self.assertTrue(sent[0]["messages"][1]["content"].startswith("A (2026-12-27): A -- xxx"))

    def test_an_invented_label_is_no_label(self):
        v = judge.ask(self.A, self.B, post=lambda body: self.reply('{"label":"related"}'))
        self.assertEqual((v.label, v.down), (None, False))

    def test_a_dead_endpoint_is_down_and_a_refused_request_is_not(self):
        def dead(body):
            raise ConnectionRefusedError("refused")

        def bad(body):
            raise urllib.error.HTTPError("u", 400, "bad", {}, None)
        self.assertTrue(judge.ask(self.A, self.B, post=dead).down)
        self.assertFalse(judge.ask(self.A, self.B, post=bad).down)

    def test_text_is_capped(self):
        self.assertEqual(judge.pair_text(self.A, self.B).count("x"), judge.SUMMARY_CHARS)

    def test_ready_only_when_loaded(self):
        def dead():
            raise ConnectionRefusedError("refused")
        self.assertTrue(judge.ready(lambda: {"id": "m", "state": "idle", "pid": 1})[0])
        self.assertFalse(judge.ready(lambda: {"id": "m", "state": "stopped", "pid": None})[0])
        self.assertFalse(judge.ready(lambda: {"id": "m", "state": "loading", "pid": 1})[0])
        self.assertFalse(judge.ready(dead)[0])


class DocumentIdTest(unittest.TestCase):
    def test_an_id_in_the_title_is_cited_not_owned(self):
        self.assertEqual(mech.own_ids("https://b.org/1", "77"), set())
        self.assertEqual(mech.doc_ids("Comment on arXiv:2612.00001", "", "https://b.org/1"), {"arxiv:2612.00001"})

    def test_own_id_wins_over_a_cited_one(self):
        self.assertEqual(mech.doc_ids("T", "builds on arXiv:2501.00001", "https://arxiv.org/abs/2612.00002v3"),
                         {"arxiv:2612.00002"})

    def test_two_cited_papers_identify_nothing(self):
        self.assertEqual(mech.doc_ids("T", "arXiv:2501.00001 and arXiv:2501.00002", "https://a.org/x"), set())

    def test_doi_forms_agree(self):
        want = {"doi:10.1038/s41586-026-01234-5"}
        for url in ("https://www.nature.com/articles/s41586-026-01234-5",
                    "https://doi.org/10.1038/S41586-026-01234-5", "https://x.org/10.1038/s41586-026-01234-5/pdf"):
            self.assertEqual(mech.doc_ids("T", "", url), want, url)

    def test_distinct_documents_needs_an_id_on_both_sides(self):
        self.assertTrue(mech.distinct_documents({"doi:1"}, {"doi:2"}))
        self.assertFalse(mech.distinct_documents({"doi:1"}, {"doi:1", "arxiv:3"}))
        self.assertFalse(mech.distinct_documents({"doi:1"}, set()))


class PollTest(LaneCase):
    def test_validators_are_sent_back_and_survive_a_304(self):
        self.tick({"a": ok(etag='"v1"', last_modified="Mon, 28 Dec 2026 10:00:00 GMT")})
        self.tick({}, NOW + dt.timedelta(hours=1))
        self.tick({}, NOW + dt.timedelta(hours=2))
        for _, prior in [c for c in self.calls if c[0] == "https://a.org/rss"][1:]:
            self.assertEqual((prior["etag"], prior["last_modified"]), ('"v1"', "Mon, 28 Dec 2026 10:00:00 GMT"))

    def test_refusal_waits_six_hours_no_answer_does_not(self):
        self.tick({"a": answer("429"), "b": answer("000", "timed out")})
        self.calls.clear()
        self.tick({}, NOW + dt.timedelta(hours=1))
        self.assertEqual([u for u, _ in self.calls], ["https://b.org/rss"])
        self.calls.clear()
        self.tick({}, NOW + dt.timedelta(hours=7))
        self.assertEqual(len(self.calls), 2)

    def test_an_unreadable_feed_costs_only_itself(self):
        got = self.tick({"a": dict(ok(), entries=None, error="not a feed"),
                         "b": ok(entry("Fine", "https://b.org/1", hours_ago(1)))})
        self.assertEqual(got, {"new": 1})
        self.assertEqual(self.conn.execute("SELECT fails FROM feeds WHERE name='a'").fetchone()[0], 1)

    def test_whatever_a_feed_throws_costs_only_itself(self):
        good = entry("Fine", "https://b.org/1", hours_ago(1))
        for exc in (LookupError("unknown encoding"), RecursionError("deep"), UnicodeDecodeError("utf-8", b"", 0, 1, "x")):
            with self.subTest(type(exc).__name__):
                self.setUp()

                def fetch(url, prior):
                    if "a.org" in url:
                        raise exc
                    return ok(good)
                lane.tick(self.conn, self.repo, self.feeds, NOW, fetch=fetch, embed=self.embed, ask=self.ask,
                          ask_topics=self.ask_topics, ready=self.ready)
                self.assertEqual(set(self.rows()), {"Fine"})
                self.assertEqual(self.conn.execute("SELECT fails FROM feeds WHERE name='a'").fetchone()[0], 1)

    def test_an_entry_that_cannot_be_stored_is_tried_again(self):
        real, said = mech.identity_keys, []
        mech.identity_keys = lambda title, *a: real(title, *a) if title != "Odd" else 1 / 0
        lane.log = said.append
        batch = ok(entry("Odd", "https://a.org/1", hours_ago(2)), entry("Fine", "https://a.org/2", hours_ago(1)))
        try:
            self.assertEqual(self.tick({"a": batch}), {"new": 1})
        finally:
            mech.identity_keys = real
        self.assertTrue(any("not stored, a: 'Odd'" in line for line in said), said)
        self.assertEqual(self.tick({"a": batch}, NOW + dt.timedelta(hours=1)), {"new": 1})

    def test_one_request_per_host_at_a_time_and_arxiv_paced(self):
        self.feeds = {str(n): {"url": "https://%s/%d" % (h, n), "domain": h}
                      for n, h in enumerate(["export.arxiv.org"] * 3 + ["h%d.org" % (i // 2) for i in range(24)])}
        busy, most, slept, lock = {}, [0], [], threading.Lock()

        def fetch(url, prior):
            host = url.split("/")[2]
            with lock:
                self.assertNotIn(host, busy)
                busy[host] = 1
                most[0] = max(most[0], len(busy))
            time.sleep(0.005)
            with lock:
                del busy[host]
            return answer("304")
        _, counts = lane.poll(self.conn, self.feeds, NOW, fetch=fetch, sleep=slept.append)
        self.assertEqual((counts["unchanged"], counts["failed"], slept), (27, 0, [4, 4]))
        self.assertLessEqual(most[0], 8)

    def test_a_changed_address_starts_afresh(self):
        self.tick({"a": answer("404")})
        self.feeds["a"]["url"] = "https://a.org/new"
        self.calls.clear()
        self.tick({}, NOW + dt.timedelta(hours=1))
        self.assertIn(("https://a.org/new", {"last_ok": None}), self.calls)     # no validators, no back-off

    def test_children_do_not_inherit_the_shells_certificate_settings(self):
        os.environ["CURL_CA_BUNDLE"] = "/nowhere.pem"
        self.addCleanup(os.environ.pop, "CURL_CA_BUNDLE", None)
        self.assertNotIn("CURL_CA_BUNDLE", lane.clean_env())
        self.assertIn("PATH", lane.clean_env())

    def test_final_response_headers_win_after_a_redirect(self):
        raw = "HTTP/2 301\r\netag: \"old\"\r\n\r\nHTTP/2 200\r\nETag: \"new\"\r\nLast-Modified: X\r\n\r\n"
        self.assertEqual(lane._last_headers(raw), {"etag": '"new"', "last-modified": "X"})


class ShellTest(unittest.TestCase):
    """What leaves the process: curl, git and the lock."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self._log, lane.log = lane.log, lambda msg: None
        self.addCleanup(setattr, lane, "log", self._log)

    def curl(self, script):
        path = os.path.join(self.d, "curl")
        with open(path, "w") as fh:
            fh.write("#!/bin/sh\n" + script)
        os.chmod(path, 0o755)
        old = os.environ["PATH"]
        os.environ["PATH"] = self.d + os.pathsep + old
        self.addCleanup(os.environ.__setitem__, "PATH", old)

    def test_the_request_is_conditional_capped_and_not_a_shell_line(self):
        self.curl('printf "%%s\\n" "$@" > %s/args; printf 304' % self.d)
        res = lane.fetch_feed("https://a.org/x?a=1&b=$(id)", {"etag": '"v1"', "last_modified": "Mon"})
        with open(os.path.join(self.d, "args")) as fh:
            args = fh.read().splitlines()
        self.assertEqual(res["status"], "304")
        for want in ('If-None-Match: "v1"', "If-Modified-Since: Mon", "--max-filesize", lane.USER_AGENT):
            self.assertIn(want, args)
        self.assertEqual(args[-2:], ["--", "https://a.org/x?a=1&b=$(id)"])

    def _git(self, *args, cwd):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"] + list(args),
                       cwd=cwd, check=True, capture_output=True)

    def test_refresh_survives_a_leftover_lock_and_a_failure(self):
        src, data = os.path.join(self.d, "src"), os.path.join(self.d, "data")
        os.mkdir(src)
        self._git("init", "-q", "-b", "main", cwd=src)
        self._git("commit", "-q", "--allow-empty", "-m", "1", cwd=src)
        self._git("clone", "-q", src, data, cwd=self.d)
        self._git("config", "--local", "lane.private", "true", cwd=data)
        with open(os.path.join(src, "f"), "w") as fh:
            fh.write("x")
        self._git("add", "f", cwd=src)
        self._git("commit", "-q", "-m", "2", cwd=src)
        lock = os.path.join(data, ".git", "index.lock")
        open(lock, "w").close()
        self.assertFalse(lane.refresh(data))            # fresh lock: someone may hold it, go on without
        os.utime(lock, (0, 0))
        self.assertTrue(lane.refresh(data))
        self.assertTrue(os.path.exists(os.path.join(data, "f")))
        self.assertFalse(lane.refresh(os.path.join(self.d, "missing")))

    def test_refresh_leaves_any_other_repository_alone(self):
        src, work = os.path.join(self.d, "src"), os.path.join(self.d, "work")
        os.mkdir(src)
        self._git("init", "-q", "-b", "main", cwd=src)
        self._git("commit", "-q", "--allow-empty", "-m", "1", cwd=src)
        self._git("clone", "-q", src, work, cwd=self.d)
        inside = os.path.join(work, "data")
        os.mkdir(inside)
        with open(os.path.join(work, "draft"), "w") as fh:
            fh.write("x")
        self._git("add", "draft", cwd=work)
        self.assertFalse(lane.refresh(work))                # not marked
        self._git("config", "--local", "lane.private", "true", cwd=work)
        self.assertFalse(lane.refresh(inside))              # git would walk up to the marked parent
        self.assertTrue(os.path.exists(os.path.join(work, "draft")))

    def test_only_refresh_refreshes_and_the_installed_clone_is_the_default(self):
        clone, seen = os.path.join(self.d, "data"), []
        for name, new in (("tick", lambda conn, repo, *a, **k: seen.append(("tick", repo))),
                          ("refresh", lambda repo: seen.append(("refresh", repo))), ("DATA_CLONE", clone)):
            self.addCleanup(setattr, lane, name, getattr(lane, name))
            setattr(lane, name, new)
        db = ["--db", os.path.join(self.d, "lane.db")]
        lane.main(db + ["tick"])
        os.makedirs(os.path.join(clone, "index", "stories"))
        lane.main(db + ["tick"])
        lane.main(db + ["tick", "--refresh"])
        lane.main(db + ["--repo", "/elsewhere", "tick"])
        self.assertEqual(seen, [("tick", lane._REPO), ("tick", clone), ("refresh", clone), ("tick", clone),
                                ("tick", "/elsewhere")])

    def test_two_ticks_never_run_at_once(self):
        db, ran, said = os.path.join(self.d, "lane.db"), [], []
        real, lane.tick = lane.tick, lambda *args, **kw: ran.append(1)   # never the network from a test
        self.addCleanup(setattr, lane, "tick", real)
        lane.log = said.append
        with open(db + ".lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_SH)
            self.assertEqual(lane.main(["--db", db, "tick"]), 0)
        self.assertEqual((ran, said), ([], ["another tick is running, nothing done"]))
        lane.main(["--db", db, "tick"])
        self.assertEqual(ran, [1])


class FeedListTest(unittest.TestCase):
    def test_the_shipped_list_is_well_formed(self):
        path = os.path.join(os.path.dirname(TOOLS), "sources", "feeds.yml")
        with open(path, encoding="utf-8") as fh:
            table = lane.registry.yaml_load(fh.read())["feeds"]
        for name, f in table.items():
            self.assertTrue(f["url"].startswith("https://"), name)
            self.assertTrue(f["domain"] and f["streams"], name)
            self.assertIn(f["lang"], ("en", "de", "fr"), name)
            self.assertTrue(f.get("enabled", True) or f.get("note"), name + ": say why it is off")
            self.assertLessEqual(set(f.get("topics", [])), set(topics.TOPICS), name)
        self.assertEqual(len({f["url"] for f in table.values()}), len(table), "one entry per address")
        self.assertTrue(set(lane.load_feeds(path)) < set(table), "disabled feeds are not polled")


    def test_a_feeds_own_topic_is_what_both_raters_gave_its_items(self):
        feeds = lane.load_feeds(os.path.join(os.path.dirname(TOOLS), "sources", "feeds.yml"))
        with open(os.path.join(TOOLS, "tests", "fixtures", "local_topics.jsonl"), encoding="utf-8") as fh:
            items = [json.loads(line) for line in fh]
        checked = 0
        for i in items:
            own = feeds.get(i["feed"], {}).get("topics")        # the sports feeds are gone
            if own:
                checked += 1
                self.assertEqual([r[0] for r in i["raters"]], own * 2, i["title"])
        self.assertGreater(checked, 30)


class EntriesTest(unittest.TestCase):
    def _read(self, body):
        with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as fh:
            fh.write(body)
        self.addCleanup(os.unlink, fh.name)
        return feedreader.read_entries(fh.name)

    def test_arxiv_item(self):
        e = self._read('<rss xmlns:arxiv="http://arxiv.org/schemas/atom"><channel><item><title>T</title>'
                       '<link>https://arxiv.org/abs/2612.1</link><description>arXiv:2612.1v1 Announce Type: '
                       'replace-cross \nAbstract: We show &lt;b&gt;X&lt;/b&gt;.</description></item></channel></rss>')[0]
        self.assertEqual((e["summary"], e["announce"], e["date"]), ("We show X .", "replace-cross", None))

    def test_identifier_and_spaced_date(self):
        e = self._read('<rdf><item><title>T</title><link>https://s.org/1</link><identifier>doi:10.1/x'
                       '</identifier><date>2026-12-24 T02:00:00 Z</date></item></rdf>')[0]
        self.assertEqual((e["guid"], e["date"]), ("doi:10.1/x", dt.datetime(2026, 12, 24, 2, tzinfo=dt.timezone.utc)))

    def test_hostile_dates_and_text_become_storable(self):
        for date in ("0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-05:00"):
            e = self._read('{"items": [{"title": "T\\ud800", "url": "https://a.org/1", "date_published": "%s"}]}' % date)[0]
            self.assertEqual((e["title"], e["date"]), ("T?", None))

    def test_a_byline_or_citation_is_not_the_description(self):
        cases = {   # as PLOS, APS, PNAS, AAS Nova, WordPress and Nature publish them
            "&lt;p&gt;by Anqi Shi, Xinyue Cui&lt;/p&gt; Background We measured it.": "Background We measured it.",
            "Author(s): Tianhan Liu&lt;br/&gt;&lt;p&gt;The tip drives molecules.&lt;/p&gt;": "The tip drives molecules.",
            "Proceedings of the National Academy of Sciences, Volume 123, Issue 51, December 2026. &lt;br/&gt;": "",
            "&lt;p&gt;Yasuo Fukui et al 2026 ApJL 1011 L36 The discovery of jets.&lt;/p&gt;": "The discovery of jets.",
            "&lt;p&gt;Real text.&lt;/p&gt;&lt;p&gt;The post T appeared first on Site.&lt;/p&gt;": "Real text.",
            "&lt;p&gt;Nature, Published online: 24 December 2026; doi:10.1038/s1&lt;/p&gt;Cells divide.": "Cells divide.",
            "&lt;p&gt;Headline&lt;/p&gt;&lt;p&gt;By Friday, two people had died.&lt;/p&gt;": "By Friday, two people had died."}
        for raw, want in cases.items():
            with self.subTest(want or raw[:20]):
                e = self._read("<rss><item><title>Headline</title><link>https://a.org/1</link>"
                               "<description>%s</description></item></rss>" % raw)[0]
                self.assertEqual(e["summary"], want)

    def test_a_picture_caption_is_not_the_title(self):
        for media in ("", "Photo: AP"):
            e = self._read('<rss xmlns:media="http://search.yahoo.com/mrss/"><item><title>Headline</title>'
                           '<media:title>%s</media:title><media:description>Caption</media:description>'
                           '<link>https://a.org/1</link><description>Text</description></item></rss>' % media)[0]
            self.assertEqual((e["title"], e["summary"]), ("Headline", "Text"))

    def test_description_wins_over_full_content(self):
        e = self._read('<rss><item><title>T</title><link>https://s.org/1</link><encoded>&lt;p&gt;Whole'
                       ' article&lt;/p&gt;</encoded><description>Short</description></item></rss>')[0]
        self.assertEqual(e["summary"], "Short")


if __name__ == "__main__":
    unittest.main()
