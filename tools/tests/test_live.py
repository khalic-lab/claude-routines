"""Spec tests for the live feed (tools/local/live.py) and its way to the page.

Contract: a story that matters gets one entry, written only from its sources; a later report of it changes
that entry and never opens a second one; only a new entry or a major change moves it up; what is not written
up stays visible as a headline; an answer that cannot be traced to a source is refused, and a mistake the
proofreading finds is corrected or the entry is not used; whatever fails waits for the next pass and costs
nothing else. No network and no model here: the writer is a stub.
"""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_local_lane import NOW, LaneCase, entry, hours_ago, lane, ok, state  # noqa: E402

import lane_health  # noqa: E402
import live  # noqa: E402
import openrouter  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORDS = "The government of the country decided on Monday to close the old bridge after experts found new damage"
BODY = "%s [1]. %s [1]. %s [1]." % (WORDS, WORDS.replace("Monday", "Tuesday"), WORDS.replace("old", "long"))


def later(h):
    return NOW + dt.timedelta(hours=h)


class LiveCase(LaneCase):
    def setUp(self):
        super().setUp()
        self.feeds = {"a": {"url": "https://a.org/rss", "domain": "a.org", "lang": "en", "streams": ["news"]},
                      "b": {"url": "https://b.org/rss", "domain": "b.org", "lang": "de", "streams": ["news"]},
                      "s": {"url": "https://s.org/rss", "domain": "s.org", "lang": "en", "streams": ["science"]}}
        self.grades, self.entry_of, self.with_, self.same, self.keep = {}, {}, {}, [], None
        self.first, self.update, self.questions, self.down = {}, {}, [], {}
        self.proof, self.texts = [], {}
        self.client = mock.Mock(month_usd=0.0, usd=0.0, calls=0, why=None, write=self.write)
        self.client.ready = lambda: (self.client.why is None, self.client.why)

    def write(self, body):
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        kind = ("choose" if '"stories":[' in system else "settle" if '"same":[' in system
                else "update" if '"change"' in system else "proof" if '"sentences":[' in system else "first")
        self.questions.append((kind, body["messages"]))
        self.client.calls += 1
        self.client.usd += 0.001
        for mark, exc in self.down.items():
            if mark in user or mark == kind:
                raise exc
        if kind == "proof":
            title = re.findall(r"Title: (.*)", user)[-1]
            got = {"sentences": [{"n": int(n), "quote": title, "source": 1, "wrong": None}
                                 for n in re.findall(r"^(\d+)\. ", user.split("SOURCE")[0], re.M)], "missing": []}
            if self.proof:
                got = self.proof.pop(0)(got)
        elif kind in ("choose", "settle"):
            titles = re.findall(r"^(\d+)\. \[.*?\] (.*?) -- ", user.split("CANDIDATES" if kind == "choose" else "PICKED")[1], re.M)
            if kind == "choose":
                got = {"stories": [{"n": int(n), "grade": self.grades.get(t, 2), "entry": self.entry_of.get(t),
                                    "with": self.with_.get(t)} for n, t in titles]}
            else:
                got = {"same": self.same, "keep": self.keep if self.keep is not None else [int(n) for n, _ in titles]}
        else:
            title = re.search(r"Title: (.*)", user.split("NEW SOURCES")[-1]).group(1)
            table = self.first if kind == "first" else self.update
            got = table.get(title, {"title": "Entry on " + title, "body": BODY, "why": None, "unknown": None})
            if isinstance(got, list):
                got = got.pop(0)
        return {"choices": [{"message": {"content": got if isinstance(got, str) else json.dumps(got)}}]}

    # one hour of the feed
    def hour(self, answers, now=NOW, **kw):
        self.tick(answers, now)
        return live.step(self.conn, self.feeds, now, self.client, read=lambda u: self.texts.get(u, ""), **kw)

    def put(self, kind):
        return [m for k, m in self.questions if k == kind]

    def entries(self, now=NOW):
        return [e for d in live.view(self.conn, self.feeds, now)["days"] for e in d["entries"]]

    def left(self, now=NOW):
        return [h["title"] for h in live.view(self.conn, self.feeds, now)["left_out"]]

    def moved(self, change, n=2, **kw):
        return dict({"change": change, "title": "Entry on Base", "body": BODY.replace("[1].", "[1][%d]." % n), "why": None,
                     "unknown": None, "update": "The bridge will now stay closed for good, the ministry said [%d]." % n}, **kw)

    def big(self, name, outlets, now=NOW):
        """A story of its own in so many outlets."""
        self.tick({"a": ok(*(entry(name + str(i), "https://a.org/%s%d" % (name, i), now) for i in range(outlets)))}, now)
        first = None
        for i, r in enumerate(self.conn.execute("SELECT id FROM items WHERE title LIKE ? ORDER BY id", (name + "%",)).fetchall()):
            self.conn.execute("UPDATE items SET domain=?, status=?, match=? WHERE id=?", (
                "o%d.org" % i, "same" if first else "new", "i:%d" % first if first else None, r["id"]))
            first = first or r["id"]

    def pass_(self, now=NOW):
        return live.step(self.conn, self.feeds, now, self.client, read=lambda u: "")

    def second(self, title="Later", label="development"):
        """The hour after, another outlet has `title` on the story of Base."""
        self.near[title], self.labels[("Base", title)] = 0.9, label
        return {"b": ok(entry(title, "https://b.org/" + title, NOW))}


class ChoosingTest(LiveCase):
    def test_what_matters_gets_an_entry_and_the_rest_stays_a_headline(self):
        self.grades = {"Base": 2, "Small": 1, "Feature": 0}
        got = self.hour({"a": ok(*(entry(t, "https://a.org/" + t, hours_ago(1)) for t in ("Base", "Small", "Feature")))})
        self.assertEqual([e["title"] for e in self.entries()], ["Entry on Base"])
        self.assertEqual(sorted(self.left()), ["Feature", "Small"])
        self.assertEqual((got["new"], got["left"]), (1, 2))

    def test_nothing_is_asked_when_nothing_is_new(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        asked = len(self.questions)
        self.hour({}, later(1))
        self.assertEqual(len(self.questions), asked)

    def test_other_desks_papers_and_refused_outlets_are_not_taken(self):
        self.feeds["arxiv-x"] = dict(self.feeds["a"], url="https://x.org/rss")
        self.hour({"s": ok(entry("Match", "https://s.org/1", hours_ago(1))), "b": ok(entry("Refused", "https://b.org/1", hours_ago(1))),
                   "arxiv-x": ok(entry("Paper", "https://x.org/1", hours_ago(1)))}, never=("b.org",))
        got = live.view(self.conn, self.feeds, NOW, never=("b.org",))
        self.assertEqual((got["days"], got["left_out"], self.questions), ([], [], []))

    def test_stories_joined_in_the_second_look_become_one_entry(self):
        self.same, self.keep = [{"n": 2, "with": 1}], [1]
        self.hour({"a": ok(entry("Strike", "https://a.org/1", hours_ago(2))), "b": ok(entry("Markets", "https://b.org/2", hours_ago(1)))})
        self.assertEqual((len(self.entries()), self.left()), (1, []))
        self.hour({}, later(1))
        self.assertEqual(len(self.entries()), 1, "both are handled")

    def test_a_story_joined_in_the_first_look_too(self):
        self.with_ = {"Markets": 1}
        self.hour({"a": ok(entry("Strike", "https://a.org/1", hours_ago(2))), "b": ok(entry("Markets", "https://b.org/2", hours_ago(1)))})
        self.assertEqual((len(self.entries()), self.left()), (1, []))

    def test_a_joined_story_the_writer_never_read_is_not_done_with(self):
        """Both are the same outlet's, so only the newer page was read: the other one's turn comes."""
        self.with_, self.update["Strike"] = {"Markets": 1}, {"change": "none"}
        self.hour(self.two("Strike", "Markets"))
        self.assertEqual((len(self.entries()), self.left()), (1, ["Strike"]))
        self.with_, self.entry_of = {}, {"Strike": 1}
        self.assertEqual(self.hour({}, later(1))["none"], 1)
        self.assertEqual((len(self.entries(later(1))), self.left(later(1))), (1, []))

    def wide(self, outlets, topics="world"):
        """One story in so many outlets, judged as nothing by the first look."""
        self.tick({"a": ok(*(entry("W%d" % i, "https://a.org/w%d" % i, hours_ago(1)) for i in range(outlets)))}, NOW)
        for i, r in enumerate(self.conn.execute("SELECT id FROM items ORDER BY id").fetchall()):
            self.conn.execute("UPDATE items SET domain=?, topics=?, status=?, match=? WHERE id=?", (
                "o%d.org" % i, topics, "same" if i else "new", "i:%d" % first if i else None, r["id"]))
            first = r["id"] if not i else first
        self.grades = {"W%d" % i: 0 for i in range(outlets)}
        live.step(self.conn, self.feeds, NOW, self.client, read=lambda u: "")
        return len(self.entries())

    def test_two_big_stories_are_not_made_one(self):
        for war, missile, entries in ((live.OWN, live.OWN, 2), (live.OWN - 1, live.OWN, 1), (live.OWN, live.OWN - 1, 1)):
            for look in ("first", "second"):
                self.setUp()
                self.big("War", war)
                self.big("Missile", missile)
                self.with_ = {"%s%d" % (n, i): 1 for n in ("Missile", "War") for i in range(5)} if look == "first" else {}
                self.same, self.keep = ([{"n": 2, "with": 1}], [1]) if look == "second" else ([], None)
                if look == "first":
                    self.with_ = {t: w for t, w in self.with_.items() if t.startswith("Missile")}
                self.pass_()
                self.assertEqual(len(self.entries()), entries, (war, missile, look))

    def test_what_joins_the_one_kept_apart_goes_with_it(self):
        for name, size in (("War", live.OWN), ("Missile", live.OWN), ("Small", 1)):
            self.big(name, size)
        self.with_ = dict({"Missile%d" % i: 1 for i in range(5)}, Small0=2)
        self.pass_()
        homes = {r["title"][:-1]: r["entry"] for r in self.conn.execute(
            "SELECT i.title, l.entry FROM live_items l JOIN items i ON i.id=l.item WHERE i.title LIKE '%0' AND l.what != 'waiting'")}
        docs = {r["id"]: json.loads(r["doc"])["title"] for r in self.conn.execute("SELECT id, doc FROM live_entries")}
        self.assertEqual(len(docs), 2)
        self.assertIn("Small", docs[homes["Missile"]] + docs[homes.get("Small", homes["Missile"])])
        self.assertNotEqual(homes["War"], homes.get("Small"))

    def test_nor_is_a_big_story_put_into_a_big_entry(self):
        for size, entries in ((live.OWN, 2), (live.OWN - 1, 1)):
            for look in ("first", "second"):
                self.setUp()
                self.entry_of, self.same, self.keep = {}, [], None
                self.big("Missile", live.OWN)
                self.pass_()
                number = self.conn.execute("SELECT id FROM live_entries").fetchone()["id"]
                self.big("War", size, later(1))
                if look == "first":
                    self.entry_of = {"War%d" % i: number for i in range(5)}
                else:
                    self.same, self.keep = [{"n": 1, "entry": number}], []
                self.update = {"War%d" % i: {"change": "none"} for i in range(5)}
                self.pass_(later(1))
                self.assertEqual(len(self.entries(later(1))), entries, (size, look))

    def test_what_many_outlets_carry_gets_an_entry_whatever_the_model_says(self):
        self.keep = []
        self.assertEqual(self.wide(live.WIDE), 1)

    def test_a_story_in_few_outlets_is_the_models_to_judge(self):
        self.assertEqual(self.wide(live.WIDE - 1), 0)

    def test_so_is_a_sports_result_everybody_carries(self):
        self.assertEqual(self.wide(live.WIDE, "switzerland,sports"), 0)

    def labelled(self, topics, outlets=1, match=None):
        """One story, its first report labelled, its copies not: (entries, headlines, questions)."""
        self.setUp()
        self.big("Match", outlets)
        self.conn.execute("UPDATE items SET topics=CASE status WHEN 'new' THEN ? END", (topics,))
        if match:
            self.conn.execute("UPDATE items SET match=? WHERE status='new'", (match,))
        self.pass_()
        return len(self.entries()), len(self.left()), len(self.put("choose"))

    def test_sport_is_left_out_altogether(self):
        for topics in ("sports", "sports,switzerland", "switzerland,sports"):
            self.assertEqual(self.labelled(topics), (0, 0, 0), topics)
        self.assertEqual(self.labelled(None, match="s:2026-12-28-sports-x"), (0, 0, 0))

    def test_what_is_more_than_sport_stays(self):
        for topics in ("security,sports", "sports,world", "switzerland", None):
            self.assertEqual(self.labelled(topics), (1, 0, 1), topics)
        self.assertEqual(self.labelled("sports", outlets=live.WIDE), (1, 0, 1), "many outlets: the model has a look")
        self.assertEqual(self.labelled("sports", outlets=live.WIDE - 1), (0, 0, 0))

    def test_sport_the_model_refuses_is_no_headline_either(self):
        self.setUp()
        self.big("Match", live.WIDE)
        self.conn.execute("UPDATE items SET topics='sports'")
        self.grades = {"Match%d" % i: 0 for i in range(live.WIDE)}
        self.pass_()
        self.assertEqual((self.entries(), self.left(), len(self.put("choose"))), ([], [], 1))

    def test_an_entry_that_is_there_is_still_updated(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(2)))})
        self.near["Later"], self.labels[("Base", "Later")] = 0.9, "development"
        self.update["Later"] = {"change": "none"}
        self.tick({"b": ok(entry("Later", "https://b.org/9", NOW))}, later(1))
        self.conn.execute("UPDATE items SET topics='sports'")
        self.assertEqual(self.pass_(later(1))["none"], 1)

    def test_no_entry_is_filed_under_sport(self):
        rows = [{"topics": "security,sports"}, {"topics": None}, {"topics": "sports,switzerland"}]
        self.assertEqual(live._topics(rows), ["security", "switzerland"])

    def test_joined_stories_that_do_not_matter_are_all_done_with(self):
        self.with_, self.grades = {"Markets": 1}, {"Strike": 1, "Markets": 0}
        self.hour({"a": ok(entry("Strike", "https://a.org/1", hours_ago(2)), entry("Markets", "https://a.org/2", hours_ago(1)))})
        self.assertEqual((self.entries(), sorted(self.left())), ([], ["Markets", "Strike"]))
        asked = len(self.questions)
        self.hour({}, later(1))
        self.assertEqual(len(self.questions), asked)

    def test_a_headline_left_out_stands_there_once(self):
        self.grades = {"Base": 1, "Kopie": 1}
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1), summary="the longest summary"))})
        self.hour(self.second("Kopie", "same"), later(1))
        self.assertEqual(self.left(later(1)), ["Base"])

    def test_the_day_has_an_end_but_not_for_what_everybody_must_know(self):
        titles = ["T%d" % i for i in range(5)]
        self.grades = {"T4": 3}
        with mock.patch.object(live, "A_DAY", 2), mock.patch.object(live, "A_PASS", 1):
            self.hour({"a": ok(*(entry(t, "https://a.org/" + t, hours_ago(9 - i)) for i, t in enumerate(titles)))})
            self.assertEqual(sorted(e["title"][9:] for e in self.entries()), ["T0", "T1", "T4"])
            self.hour({"a": ok(entry("N1", "https://a.org/n1", NOW), entry("N2", "https://a.org/n2", NOW))}, later(1))
            self.assertEqual(len(self.entries(later(1))), 4, "a full day still takes A_PASS an hour")
        with mock.patch.object(live, "A_DAY", 2), mock.patch.object(live, "A_PASS", 2):
            self.hour({"a": ok(*(entry("M%d" % i, "https://a.org/m%d" % i, later(1)) for i in range(3)))}, later(2))
            self.assertEqual(len(self.entries(later(2))), 6)

    def test_a_story_left_out_is_judged_again_when_another_outlet_has_it(self):
        self.grades = {"Base": 1}
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1), summary="the longest summary"))})
        self.assertEqual(self.entries(), [])
        self.grades = {"Base": 2}
        self.hour(self.second("Kopie", "same"), later(1))
        self.assertEqual((len(self.entries()), self.left(later(1))), (1, []))

    def two(self, a="Base", b="Second"):
        return {"a": ok(entry(a, "https://a.org/1", hours_ago(2)), entry(b, "https://a.org/2", hours_ago(1)))}

    def test_a_story_that_cannot_be_judged_holds_up_only_itself(self):
        self.hour({"a": ok(entry("Old", "https://a.org/0", hours_ago(3)))})
        self.down = {"Poison": urllib.error.HTTPError("u", 422, "x", None, None)}
        self.entry_of, self.update["News"] = {"News": 1}, self.moved("major", n=2)
        many = [entry("P%d" % i, "https://a.org/p%d" % i, NOW) for i in range(9)] + [entry("Poison", "https://a.org/x", NOW)]
        got = self.hour({"a": ok(*many), "b": ok(entry("News", "https://b.org/1", NOW))}, later(1))
        self.assertEqual((got["new"], got["major"], got["failed"]), (9, 1, 1))
        self.assertEqual(self.left(later(1)), ["Poison"])
        for h in range(2, live.GIVE_UP + 1):
            self.hour({}, later(h))
        asked = len(self.questions)
        self.hour({}, later(9))
        self.assertEqual((len(self.questions), self.left(later(9))), (asked, ["Poison"]))

    def test_a_model_that_judges_nothing_is_not_asked_for_ever(self):
        self.down = {"choose": live.Unusable("nonsense")}
        got = self.hour({"a": ok(*(entry("P%d" % i, "https://a.org/p%d" % i, hours_ago(1)) for i in range(16)))})
        self.assertEqual((got["failed"], len(self.questions), len(self.left())), (16, 3, 16))

    def test_without_a_second_look_the_first_decides(self):
        self.down, self.grades = {"settle": live.Unusable("nonsense")}, {"Base": 2, "Second": 3, "Third": 2}
        with mock.patch.object(live, "A_DAY", 1), mock.patch.object(live, "A_PASS", 1):
            self.hour({"a": ok(*(entry(t, "https://a.org/" + t, hours_ago(1)) for t in ("Base", "Second", "Third")))})
        self.assertEqual(([e["title"] for e in self.entries()], len(self.left())), (["Entry on Second"], 2))

    def joined(self):
        """Two stories the first look took for one, as sources [1] and [2]."""
        self.with_ = {"Second": 1}
        self.feeds["a"]["domain"] = None        # each item is its own outlet: both are read
        return {"a": ok(entry("Base", "https://a.org/1", hours_ago(2))), "b": ok(entry("Second", "https://b.org/2", hours_ago(1)))}

    def test_a_report_of_something_else_gets_its_own_entry(self):
        good = {"title": "One", "body": BODY, "why": None, "unknown": None, "other": [2]}
        self.first["Base"] = self.first["Second"] = [good, dict(good, title="Two", other=[])]
        answers = self.joined()
        self.hour(answers)
        e, = self.entries()
        self.assertEqual((e["title"], [s["n"] for s in e["sources"]], e["also"], self.left()), ("One", [1], [], ["Second"]))
        self.assertEqual(len(json.loads(self.conn.execute("SELECT doc FROM live_entries").fetchone()["doc"])["sources"]), 1)
        self.assertNotIn("SOURCE [2]", self.put("proof")[0][1]["content"])
        self.with_ = {}
        self.hour({}, later(1))
        self.assertEqual((sorted(e["title"] for e in self.entries(later(1))), self.left(later(1))), (["One", "Two"], []))

    def test_what_is_set_apart_must_make_sense(self):
        good = {"title": "One", "body": BODY, "why": None, "unknown": None}
        for other in ([1], [1, 2], [3], "2", [2.0]):       # cited, all, unknown, no list, no whole number
            self.first["Base"] = self.first["Second"] = [dict(good, other=other), dict(good, title="Fine", other=[])]
            self.hour(self.joined()) if not self.questions else self.hour({}, NOW)
            self.assertEqual([e["title"] for e in self.entries()], ["Fine"], other)
            self.conn.executescript("DELETE FROM live_entries; DELETE FROM live_items;")

    def test_an_update_sets_apart_what_is_something_else(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.entry_of, self.update["Unlike"] = {"Unlike": 1}, {"change": "none", "other": [2]}
        self.hour({"b": ok(entry("Unlike", "https://b.org/3", NOW))}, later(1))
        e, = self.entries(later(1))
        self.assertEqual((e["also"], e["updates"], self.left(later(1))), ([], [], ["Unlike"]))
        self.entry_of = {}
        self.hour({}, later(2))
        self.assertEqual(len(self.entries(later(2))), 2)

    def test_an_update_from_one_report_leaves_the_other_out(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.entry_of = {"X": 1, "Y": 1}
        self.update["X"] = self.update["Y"] = self.moved("major", n=2, other=[3])
        got = self.hour({"a": ok(entry("X", "https://a.org/3", NOW)), "b": ok(entry("Y", "https://b.org/4", later(1)))}, later(1))
        self.assertEqual((got["major"], self.left(later(1))), (1, ["Y"]))
        self.assertNotIn("SOURCE [3]", self.put("proof")[-1][1]["content"])

    def set_apart(self):
        """An hour in which the writer says that Unlike is another event than entry 1."""
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.entry_of, self.update["Unlike"] = {"Unlike": 1}, {"change": "none", "other": [2]}
        self.hour({"b": ok(entry("Unlike", "https://b.org/3", NOW))}, later(1))

    def test_what_was_set_apart_is_not_put_there_again(self):
        for look in ("first", "second"):
            self.setUp()
            self.set_apart()
            if look == "second":
                self.entry_of, self.same, self.keep = {}, [{"n": 1, "entry": 1}], []
            self.hour({}, later(2))
            self.assertEqual(([e["title"] for e in self.entries(later(2))], self.left(later(2))),
                             (["Entry on Unlike", "Entry on Base"], []), look)

    def test_not_even_when_the_lane_tied_it_to_that_entry(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.update["Later"] = {"change": "none", "other": [2]}
        self.hour(self.second(), later(1))
        self.assertEqual(self.left(later(1)), ["Later"])
        self.hour({}, later(2))
        self.assertEqual((len(self.entries(later(2))), self.left(later(2))), (2, []))

    def test_one_report_inside_a_story_can_be_set_apart(self):
        """The lane took a ticker's new headline for a copy; the writer saw that it is something else."""
        self.near["Ticker"], self.labels[("Base", "Ticker")] = 0.9, "same"
        good = {"title": "One", "body": BODY, "why": None, "unknown": None}
        self.first["Base"], self.first["Ticker"] = dict(good, other=[2]), dict(good, title="Two")
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(2)))}, hours_ago(1))
        self.hour({"b": ok(entry("Ticker", "https://b.org/2", hours_ago(1)))})
        self.assertEqual(([e["title"] for e in self.entries()], len(self.left())), (["One"], 1))
        self.hour({}, later(1))
        self.assertEqual(([e["title"] for e in self.entries(later(1))], self.left(later(1))), (["Two", "One"], []))
        shown = self.put("first")[-1][1]["content"]
        self.assertEqual(len(re.findall(r"SOURCE \[", shown)), 1, "only the report set apart")

    def whats(self):
        return {r["title"]: r["what"] for r in self.conn.execute(
            "SELECT i.title, l.what FROM live_items l JOIN items i ON i.id=l.item")}

    def pair(self, name, hours, now=NOW):
        """One story of the lane's: two reports, `hours` old."""
        self.tick({"a": ok(*(entry(name + str(i), "https://a.org/%s%d" % (name, i), now - dt.timedelta(hours=h))
                             for i, h in enumerate(hours)))}, now)
        one, two = [r["id"] for r in self.conn.execute("SELECT id FROM items WHERE title LIKE ? ORDER BY title", (name + "%",))]
        self.conn.execute("UPDATE items SET status='same', match=? WHERE id=?", ("i:%d" % one, two))

    def test_a_joined_story_never_read_is_found_wherever_it_was_joined(self):
        """All reports are one outlet's, so only the newest, of the first story, is read."""
        self.pair("Strike", (5, 1))
        self.pair("Markets", (4, 3))
        self.with_ = {"Markets0": 1, "Markets1": 1}
        self.pass_()
        self.assertEqual(self.whats(), {"Strike0": "used", "Strike1": "used"})
        self.setUp()
        self.hour({"b": ok(entry("Base", "https://b.org/1", hours_ago(1)))})
        self.pair("Strike", (5, 1), later(1))
        self.pair("Markets", (4, 3), later(1))
        self.entry_of = {t: 1 for t in ("Strike0", "Strike1", "Markets0", "Markets1")}
        self.update["Strike1"] = {"change": "none"}
        self.pass_(later(1))
        self.assertEqual(self.whats(), {"Base": "used", "Strike0": "used", "Strike1": "used"})

    def test_a_story_set_apart_takes_all_its_reports_along(self):
        self.hour({"b": ok(entry("Base", "https://b.org/1", hours_ago(1)))})
        self.pair("Unlike", (4, 3), later(1))
        self.entry_of = {"Unlike0": 1, "Unlike1": 1}
        self.update["Unlike1"] = {"change": "none", "other": [2]}
        self.pass_(later(1))
        self.assertEqual(self.whats(), {"Base": "used", "Unlike0": "apart", "Unlike1": "apart"})

    def test_later_reports_of_the_story_do_not_tick_off_what_was_set_apart(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.near.update(Ticker=0.9, Kopie=0.9)
        self.labels.update({("Base", "Ticker"): "same", ("Base", "Kopie"): "same"})
        self.update.update(Ticker={"change": "none", "other": [2]}, Kopie={"change": "none"})
        self.first["Ticker"] = "nonsense"
        self.hour({"b": ok(entry("Ticker", "https://b.org/2", NOW))}, later(1))
        self.hour({"a": ok(entry("Kopie", "https://a.org/3", later(1)))}, later(2))
        self.assertEqual(self.whats(), {"Base": "used", "Ticker": "apart", "Kopie": "used"})

    def test_nor_with_another_new_story(self):
        for look in ("first", "second"):
            self.setUp()
            self.set_apart()
            self.entry_of = {}
            if look == "first":
                self.with_ = {"Unlike": 1}
            else:
                self.same, self.keep = [{"n": 2, "with": 1}], [1]
            self.hour({"a": ok(entry("Afore", "https://a.org/9", hours_ago(3)))}, later(2))
            self.assertEqual(len(self.entries(later(2))), 3, look)

    def test_what_was_set_apart_and_matters_little_ends_as_a_headline(self):
        self.set_apart()
        self.grades = {"Unlike": 1}
        self.hour({}, later(2))
        asked = len(self.questions)
        self.hour({}, later(3))
        self.assertEqual((len(self.questions), self.left(later(3))), (asked, ["Unlike"]))

    def test_what_was_set_apart_stands_alone_until_it_is_written(self):
        self.set_apart()
        self.first["Unlike"] = "nonsense"
        self.hour({}, later(2))
        self.assertEqual(self.conn.execute("SELECT what, tries FROM live_items WHERE what != 'used'").fetchone()[:], ("apart", 1))
        for h in range(3, live.GIVE_UP + 2):
            self.hour({}, later(h))
        asked = len(self.questions)
        self.hour({}, later(9))
        self.assertEqual((len(self.questions), self.left(later(9))), (asked, ["Unlike"]))

    def test_a_story_not_read_yet_loses_no_try(self):
        self.with_ = {"Markets": 1}
        self.hour(self.two("Strike", "Markets"))
        self.assertEqual([r["what"] for r in self.conn.execute("SELECT what FROM live_items")], ["used"])
        self.assertEqual(self.left(), ["Strike"])

    def test_a_number_that_is_not_whole_is_refused(self):
        for same, keep in (([{"n": 2, "with": 1.0}], [1]), ([], [1.0, 2])):
            self.same, self.keep = same, keep
            self.questions.clear()
            self.hour(self.two(), NOW) if not self.entries() else self.hour({}, later(1))
            self.assertEqual(len(self.put("settle")), 2)
            self.conn.executescript("DELETE FROM live_entries; DELETE FROM live_items;")

    def test_what_the_lane_ties_through_something_else_is_one_story(self):
        """Two reports of one story already published, or of an item of another desk, are one entry."""
        self.hour(self.two())
        self.conn.executescript("DELETE FROM live_entries; DELETE FROM live_items; UPDATE items SET status='same', match='s:st-1';")
        self.hour({}, later(1))
        self.assertEqual(len(self.entries(later(1))), 1)
        self.conn.executescript("DELETE FROM live_entries; DELETE FROM live_items; UPDATE items SET status='new', match=NULL WHERE id=1;")
        self.hour({}, later(1), became={"i:1": "s:st-1"})
        self.assertEqual(len(self.entries(later(1))), 1)

    def test_a_report_of_a_story_whose_first_item_is_old_finds_its_entry(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.update["Later"] = self.moved("major")
        self.hour(self.second(), later(30))
        self.conn.execute("UPDATE items SET first_seen=? WHERE id=2", (state.iso(later(1)),))
        self.near["Third"], self.labels[("Base", "Third")] = 0.9, "same"
        self.hour({"b": ok(entry("Third", "https://b.org/3", later(80)))}, later(80))
        self.assertEqual(len(self.entries(later(80))), 1)

    def test_an_answer_about_other_stories_is_refused(self):
        for bad in ({"stories": []}, {"stories": [{"n": 1, "grade": 5}]}, {"stories": [{"n": 1, "grade": 2, "entry": 99}]},
                    {"stories": [{"n": 1, "grade": 2, "with": 1}]}):
            client = mock.Mock(write=lambda b: {"choices": [{"message": {"content": json.dumps(bad)}}]})
            story = {"items": [{"id": 1, "title": "T", "summary": "", "domain": "a.org", "feed": "a"}]}
            self.assertRaises(live.Unusable, live._choose, client, [story], {})
            self.assertEqual(live.choose(client, [story], {}), [story])


class CheckTest(unittest.TestCase):
    def doc(self, body=BODY, **kw):
        live.check(dict({"title": "T", "body": body}, **kw), {1: "about 75'000 people, 1,2 Mio, deux morts", 2: "x"}, (5, 400))

    def test_a_good_entry_passes(self):
        self.doc(BODY + " It names “massive” Russian strikes and the U.S. Army in St. Gallen [1][2].", why="It matters [1].")

    def test_a_sentence_without_a_source_is_refused(self):
        self.assertRaisesRegex(live.Unusable, "no citation", self.doc, BODY + " Nobody knows who will pay for all this.")

    def test_a_citation_is_not_a_name(self):
        for bad in (" [1] reported three people killed on Monday [2].", " The figures differ: [1] gives three killed [2].",
                    " It fell on Monday, according to [1][2] and others [2]."):
            self.assertRaisesRegex(live.Unusable, "used as a name", self.doc, BODY + "\n" + bad.strip())
        self.doc(BODY + " It fell on Monday [1] and rose on Tuesday, [2] while the bank stayed shut [1].")

    def test_a_source_that_does_not_exist_is_refused(self):
        self.assertRaisesRegex(live.Unusable, "no source 7", self.doc, BODY, unknown="Who did it [7].")

    def test_a_number_no_source_has_is_refused_wherever_it_stands(self):
        for kw in ({"title": "83 dead"}, {"why": "It cost 83 lives [1]."}, {"body": BODY + " It hit 83 homes on that day [1]."}):
            self.assertRaisesRegex(live.Unusable, "83", self.doc, **dict({"body": BODY}, **kw))

    def test_one_number_in_other_clothes_is_the_same_number(self):
        self.doc(BODY + " It hit 75,000 people, or 75 000, with 2 dead and 1.2 million euros lost [1].")
        self.assertRaises(live.Unusable, self.doc, BODY + " It hit 76,000 people on that same day [1].")
        self.doc(BODY + " It cost them 1,200,000 euros in all, says the bank [1].")
        self.assertEqual(live.loose_numbers("1.2 million, 2 Mio", ["1'200'000 und 2'000'000"]), [])

    def test_more_zeros_are_another_number(self):
        for text, source in (("200 hurt", "20 hurt"), ("280 dead", "28 dead"), ("2000 hurt", "20 hurt"), ("20 million", "200 people"),
                             ("200 hurt", "20 million")):
            self.assertEqual(len(live.loose_numbers(text, [source])), 1, text)

    def test_when_a_report_came_out_is_no_number_of_the_story(self):
        row = {"id": 1, "domain": "a.org", "feed": "a", "at": "2026-12-28T10:47:00Z", "url": "u", "title": "T", "summary": "S"}
        (_, said, shown), = live._sources([row], {}, 1, lambda u: "")
        self.assertEqual(live.numbers(said), set())
        self.assertIn("2026-12-28 10:47", shown)

    def test_half_a_character_is_refused(self):
        self.assertRaises(ValueError, self.doc, BODY, title="Fire \ud83d")

    def test_length_and_shape(self):
        self.assertRaisesRegex(live.Unusable, "words", live.check, {"title": "T", "body": "Short [1]."}, {1: ""}, live.WORDS_FIRST)
        self.assertRaisesRegex(live.Unusable, "longer", self.doc, title="T" * 91)
        self.assertRaises(live.Unusable, self.doc, body=None)
        self.assertRaises(live.Unusable, self.doc, why=["a list"])


class WritingTest(LiveCase):
    def base(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})

    def test_a_refused_answer_is_asked_for_once_more_with_the_reason(self):
        self.first["Base"] = [{"title": "T", "body": BODY + " It killed 83 people in the old town [1]."},
                              {"title": "Good", "body": BODY, "why": None, "unknown": None}]
        self.base()
        self.assertEqual([e["title"] for e in self.entries()], ["Good"])
        self.assertIn("83", self.put("first")[-1][-1]["content"])

    def test_a_story_that_cannot_be_written_waits_and_ends_as_a_headline(self):
        self.first["Base"] = "not JSON"
        self.base()
        for h in range(1, live.GIVE_UP):
            self.assertEqual((self.entries(), self.left()), ([], ["Base"]), "nobody has to miss it meanwhile")
            self.hour({}, later(h))
        self.assertEqual((self.entries(), self.left()), ([], ["Base"]))
        asked = len(self.questions)
        self.hour({}, later(9))
        self.assertEqual(len(self.questions), asked)

    def test_a_story_that_failed_once_is_tried_again(self):
        self.first["Base"] = "not JSON"
        self.base()
        del self.first["Base"]
        self.hour({}, later(1))
        self.assertEqual((len(self.entries(later(1))), self.left(later(1))), (1, []))

    def test_a_page_with_nothing_in_it_gets_no_entry(self):
        self.first["Base"] = {"title": None}
        got = self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.assertEqual((got["left"], got["failed"]), (1, 0))
        self.assertEqual((self.entries(), self.left()), ([], ["Base"]))

    def test_the_same_report_elsewhere_changes_nothing_but_the_outlets(self):
        self.base()
        self.update["Kopie"] = {"change": "none"}
        self.assertEqual(self.hour(self.second("Kopie", "same"), later(1))["none"], 1)
        e, = self.entries(later(1))
        self.assertEqual((e["also"], e["updates"], e["moved"]), (["b.org"], [], state.iso(NOW)))

    def test_a_detail_is_added_and_the_entry_stays_where_it_is(self):
        self.base()
        self.update["Later"] = self.moved("minor")
        self.hour(self.second(), later(1))
        e, = self.entries(later(1))
        self.assertEqual((e["moved"], len(e["updates"]), e["updates"][0]["major"]), (state.iso(NOW), 1, False))

    def test_a_story_that_moves_goes_up_with_its_text_and_sources(self):
        self.base()
        self.hour({"a": ok(entry("Other", "https://a.org/2", NOW))}, later(1))
        self.update["Later"] = self.moved("major", title="Bridge closed for good")
        self.near["Later"], self.labels[("Base", "Later")] = 0.9, "development"
        self.hour({"b": ok(entry("Later", "https://b.org/2", later(2)))}, later(2))
        top, second = self.entries(later(2))
        self.assertEqual((top["title"], top["moved"], [s["domain"] for s in top["sources"]]),
                         ("Bridge closed for good", state.iso(later(2)), ["a.org", "b.org"]))
        self.assertEqual(second["title"], "Entry on Other")

    def test_one_article_under_two_addresses_is_one_report(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1?maca=x", hours_ago(1)))})
        self.near["Later"], self.labels[("Base", "Later")] = 0.9, "development"
        self.assertEqual(self.hour({"a": ok(entry("Later", "https://a.org/1?maca=y", NOW))}, later(1))["none"], 1)
        self.assertEqual(self.put("update"), [])

    def test_an_update_must_rest_on_a_new_source(self):
        self.base()
        self.update["Later"] = self.moved("major", update="The bridge will now stay closed for good [1].")
        self.assertEqual(self.hour(self.second(), later(1))["failed"], 1)
        self.assertEqual(self.entries(later(1))[0]["updates"], [])

    def test_a_story_the_model_puts_with_an_open_entry_updates_it(self):
        self.base()
        self.entry_of, self.update["Unlike"] = {"Unlike": 1}, self.moved("major")
        self.hour({"b": ok(entry("Unlike", "https://b.org/3", NOW))}, later(1))
        self.assertEqual([len(e["updates"]) for e in self.entries(later(1))], [1])

    def test_numbers_an_entry_already_has_stand_in_its_next_version(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1), summary="It cost 83 million."))})
        self.update["Later"] = self.moved("major", body=BODY + " It cost 83 million in all [1][2].")
        self.assertEqual(self.hour(self.second(), later(1))["major"], 1)

    def test_a_number_from_an_update_stands_in_the_one_after(self):
        self.base()
        self.update["Later"] = self.moved("minor")
        self.near["Later"], self.labels[("Base", "Later")] = 0.9, "development"
        self.hour({"b": ok(entry("Later", "https://b.org/2", NOW, summary="It cost 83 million."))}, later(1))
        self.near["Third"], self.labels[("Base", "Third")] = 0.9, "development"
        self.update["Third"] = self.moved("major", n=3, body=BODY + " It cost 83 million in all [2][3].")
        self.assertEqual(self.hour({"b": ok(entry("Third", "https://b.org/3", later(1)))}, later(2))["major"], 1)

    def test_two_stories_for_one_entry_are_one_update(self):
        self.base()
        self.entry_of = {"X": 1, "Y": 1}
        self.update["X"] = self.update["Y"] = self.moved("major")
        self.hour({"b": ok(entry("X", "https://b.org/3", NOW)), "a": ok(entry("Y", "https://a.org/4", NOW))}, later(1))
        self.assertEqual((len(self.put("update")), len(self.entries(later(1))[0]["updates"])), (1, 1))

    def test_a_headline_that_joins_an_entry_leaves_the_list(self):
        self.grades = {"Base": 1}
        self.base()
        self.hour({"a": ok(entry("Main", "https://a.org/2", NOW))}, later(1))
        self.assertEqual(self.left(later(1)), ["Base"])
        self.entry_of, self.update["Later"] = {"Base": 1, "Later": 1}, self.moved("major")
        self.hour(self.second("Later", "same"), later(2))
        self.assertEqual((len(self.entries(later(2))), self.left(later(2))), (1, []))

    def test_a_dead_service_is_asked_once_and_then_left_alone(self):
        self.down = {"first": openrouter.Down("gone")}
        with mock.patch.object(live, "AT_ONCE", 1):
            self.assertRaises(openrouter.Down, self.hour, self.two())
        self.assertEqual(len(self.put("first")), 1)
        self.assertEqual(sorted(self.left()), ["Base", "Second"])

    def two(self):
        return {"a": ok(entry("Base", "https://a.org/1", hours_ago(2)), entry("Second", "https://a.org/2", hours_ago(1)))}

    def test_a_pass_ends_in_time_and_the_rest_waits(self):
        # the service is so slow that the time is up after the first entry, then after the first question
        for last, now in (("proof", NOW), ("settle", later(1))):
            self.client.write = lambda body, n=len(self.put(last)): (
                self.write(body), clock.append(live.PASS_TIME + 1) if len(self.put(last)) > n else None)[0]
            clock = [0]
            with mock.patch.object(live, "AT_ONCE", 1), mock.patch.object(live.time, "monotonic", lambda: clock[-1]):
                if last == "proof":
                    self.assertEqual(self.hour(self.two())["new"], 1)
                else:
                    self.assertRaises(live.Late, self.hour, {}, now)
            self.assertEqual((len(self.entries(now)), len(self.left(now))), (1, 1))
        self.client.write = self.write
        self.hour({}, later(2))
        self.assertEqual(len(self.entries(later(2))), 2)

    def test_the_service_going_down_keeps_what_is_done_and_the_rest_waits(self):
        self.down = {"Title: Second": openrouter.Down("gone")}
        two = {"a": ok(entry("Base", "https://a.org/1", hours_ago(2)), entry("Second", "https://a.org/2", hours_ago(1)))}
        self.assertRaises(openrouter.Down, self.hour, two)
        self.assertEqual([e["title"] for e in self.entries()], ["Entry on Base"])
        self.down = {}
        self.hour({}, later(1))
        self.assertEqual(len(self.entries()), 2)

    def test_a_request_the_service_refuses_costs_that_story_only(self):
        self.down = {"Title: Second": urllib.error.HTTPError("u", 422, "x", None, None)}
        got = self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(2)), entry("Second", "https://a.org/2", hours_ago(1)))})
        self.assertEqual((got["new"], got["failed"]), (1, 1))

    def test_outlets_the_reader_trusts_less_are_read_last(self):
        rows = [{"domain": d, "feed": f, "at": "2026-12-28T0%d" % i, "url": d} for i, (d, f) in
                enumerate((("weak.org", "a"), ("a.org", "a"), ("b.org", "b"), ("c.org", "a"), ("d.org", "a")))]
        self.assertEqual([r["domain"] for r in live._pick(rows, self.feeds, ("weak.org",))], ["a.org", "b.org", "c.org", "d.org", "weak.org"])


    def test_a_mistake_found_in_proofreading_is_corrected_before_anything_is_stored(self):
        def wrong(got):
            got["sentences"][1]["wrong"] = "the ministry said it, not the government"
            return got
        self.proof = [wrong]
        self.first["Base"] = [{"title": "Draft", "body": BODY}, {"title": "Better", "body": BODY}]
        self.base()
        self.assertEqual([e["title"] for e in self.entries()], ["Better"])
        role, told = self.put("first")[-1][-2:]
        self.assertIn("Draft", role["content"])
        self.assertIn('"%s [1].": the ministry said it' % WORDS, told["content"])

    def test_an_entry_with_a_known_mistake_is_not_used(self):
        self.proof = [lambda got: dict(got, sentences=[dict(x, wrong="no") for x in got["sentences"]])]
        self.first["Base"] = [{"title": "Draft", "body": BODY}, "sorry", "sorry"]
        self.assertEqual(self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})["failed"], 1)
        self.assertEqual((self.entries(), self.left()), ([], ["Base"]))

    def test_a_passage_must_stand_in_a_source(self):
        def quotes(*q):
            return lambda got: dict(got, sentences=[dict(x, quote=t) for x, t in zip(got["sentences"], (None,) + q)])
        client, doc, shown = self.client, {"title": "T", "body": BODY}, "SOURCE [1] a.org\nTitle: The old bridge, «damaged» on Monday\nText: x"
        self.proof = [quotes("the OLD bridge damaged", "The old ... on Monday", "bridge")]
        self.assertEqual(live.proofread(client, doc, shown), [])
        self.proof = [quotes("the new bridge", None, "old bri")]
        self.assertEqual([line.rsplit(": ", 1)[1] for line in live.proofread(client, doc, shown)], ["no passage of a source says this"] * 3)

    def test_what_is_missing_counts_only_with_its_passage(self):
        shown = "SOURCE [1] a.org\nTitle: The mayor denies it\nText: x"
        self.proof = [lambda got: dict(got, missing=[{"source": 1, "quote": q, "why": "a denial"} for q in ("mayor denies", "mayor admits")])]
        self.assertEqual(live.proofread(self.client, {"title": "T", "body": BODY}, shown), ['Missing, source [1] says "mayor denies": a denial'])

    def test_a_proofreading_that_skips_a_sentence_is_asked_for_again(self):
        self.proof = [lambda got: {"sentences": got["sentences"][:2]}]
        self.base()
        self.assertEqual((len(self.entries()), len(self.put("proof"))), (1, 2))
        self.assertIn("each of the 4 sentences", self.put("proof")[-1][-1]["content"])

    def test_an_update_is_proofread_with_the_entry_before_it(self):
        self.base()
        self.update["Later"] = [self.moved("major", title="Draft"), self.moved("major", title="Better")]
        self.proof = [lambda got: dict(got, missing=[{"source": 2, "quote": "Later", "why": "x"}])]
        self.assertEqual(self.hour(self.second(), later(1))["major"], 1)
        self.assertEqual(self.entries(later(1))[0]["title"], "Better")
        self.assertRegex(self.put("proof")[-1][1]["content"], r"SOURCE \[0\][^\n]*\n[^\n]*Entry on Base")

    def test_pages_with_a_text_are_read_before_those_without(self):
        rows = [{"id": 1, "domain": "%s.org" % c, "feed": "a", "at": "2026-12-28T00:00:00Z", "url": c, "title": c, "summary": ""} for c in "abcdefghi"]
        got = live._sources(rows, self.feeds, 5, lambda u: "word " * 200 if u in "bdg" else "short")
        self.assertEqual([(s["n"], s["domain"][0]) for s, _, _ in got], [(5, "b"), (6, "d"), (7, "g"), (8, "a")])
        self.assertIn("only the summary", got[3][2])
        self.assertNotIn("short", got[3][2] + got[3][1])

    def test_what_is_not_the_article_is_cut(self):
        self.assertEqual(live.clean("One.\nRecommended Stories\nlist of 2 items\nlist 1 of 2Other\nend of list\nTwo."), "One.\nTwo.")
        self.assertEqual(live.clean("Ein Punkt.\nCe résumé a-t-il été utile ?\nℹ️ Résumé proposé par l'IA et validé. En savoir plus\nLe texte.\nLire aussi : autre\nÀ lire aussiEncore\nFin."),
                         "Le texte.\nFin.")
        self.assertEqual(live.clean("A\n4 min\nB\n3 min\nC\n14 min\nD"), "")
        self.assertEqual(live.clean("It took\n4 min\nto read. Elle va lire aussi ce livre."), "It took\n4 min\nto read. Elle va lire aussi ce livre.")


class PageTest(LiveCase):
    def test_text_is_escaped_and_citations_become_links_to_reports_only(self):
        src = {1: {"n": 1, "url": 'https://a.org/?q="x"', "domain": "a.org", "title": "<b>"}, 2: {"n": 2, "url": "javascript:x", "domain": "b", "title": ""}}
        got = live._html("<script> & more [1][2].", src)
        self.assertTrue(got.startswith("&lt;script&gt; &amp; more<a "), got)
        self.assertIn('href="https://a.org/?q=&quot;x&quot;"', got)
        self.assertNotIn("javascript", got)
        self.assertNotIn("<b>", got)

    def test_days_and_times_are_the_readers(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))}, NOW.replace(hour=23, minute=30))
        got = live.view(self.conn, self.feeds, NOW.replace(hour=23, minute=30))
        self.assertEqual((got["days"][0]["label"], got["days"][0]["entries"][0]["time"]), ("Tuesday 29 December", "00:30"))

    def test_of_one_hour_the_weightiest_then_the_most_reported_comes_first(self):
        self.big("Wide", 3)
        self.big("War", 2)
        self.big("Small", 1)
        self.grades = {t + str(i): g for t, g in (("Wide", 2), ("War", 3), ("Small", 2)) for i in range(3)}
        self.pass_()
        self.conn.execute("UPDATE live_entries SET id=id+10 WHERE doc LIKE '%Entry on Small%'")
        self.assertEqual([re.sub(r"Entry on |\d", "", e["title"]) for e in self.entries()], ["War", "Wide", "Small"])

    def test_an_old_entry_leaves_the_page(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.assertEqual(len(self.entries(later(71))), 1)
        self.assertEqual(self.entries(later(73)), [])

    def test_reports_that_add_nothing_do_not_keep_an_entry(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.update["Kopie"] = {"change": "none"}
        self.hour(self.second("Kopie", "same"), later(40))
        self.assertEqual((live.view(self.conn, self.feeds, later(41))["changed"], self.entries(later(73))), (state.iso(NOW), []))

    def test_a_copy_of_something_that_is_not_here_is_listed_once(self):
        self.grades = {"Base": 1, "Second": 1}
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(2)), entry("Second", "https://a.org/2", hours_ago(1)))})
        self.conn.execute("UPDATE items SET status='same', match='s:st-1'")
        self.assertEqual(self.left(), ["Base"])

    def test_a_copy_of_what_the_page_shows_is_not_listed(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.tick(self.second("Kopie", "same"), later(1))
        self.assertEqual(self.left(later(1)), [])

    def test_what_no_pass_has_come_to_is_listed(self):
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(1))), "b": ok(entry("Refused", "https://b.org/1", hours_ago(1)))}, NOW)
        self.assertEqual([h["title"] for h in live.view(self.conn, self.feeds, NOW, never=("b.org",))["left_out"]], ["Base"])

    def test_a_link_that_is_not_a_web_address_is_not_printed(self):
        self.grades = {"Second": 1}
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(2)), entry("Second", "https://a.org/2", hours_ago(1)))})
        self.conn.execute("UPDATE items SET url='javascript:alert(1)//'")
        self.conn.execute("UPDATE live_entries SET doc=replace(doc, 'https://a.org/1', 'javascript:alert(1)//')")
        self.assertNotIn("javascript", json.dumps(live.view(self.conn, self.feeds, NOW)))
        with open(os.path.join(REPO, "_layouts", "live.html"), encoding="utf-8") as fh:
            self.assertEqual(len(re.findall(r'{% if [sh]\.url != "" %}<a href="{{ [sh]\.url \| escape }}"', fh.read())), 2)

    @unittest.skipUnless(shutil.which("ruby"), "ruby not available")
    def test_no_headline_can_stop_the_sites_build(self):
        """Jekyll reads the file with Ruby's YAML."""
        self.grades = {"Base": 1}
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.conn.execute("UPDATE items SET title=?", ("Trump\x92s \x7f plan\ufeff \u2028 \U0001f525 caf\xe9 \uffff",))
        path = os.path.join(self.repo, "news.json")
        live.save(self.conn, self.feeds, NOW, path)
        run = subprocess.run(["ruby", "-ryaml", "-e", "print YAML.load(File.read(ARGV[0], encoding: 'UTF-8'))['left_out'][0]['title']", path],
                             capture_output=True, text=True, env=dict(os.environ, LC_ALL="en_US.UTF-8"))
        self.assertEqual((run.returncode, run.stdout.split()), (0, ["Trumps", "plan", "\U0001f525", "caf\xe9"]), run.stderr[-300:])

    def test_the_file_is_written_only_when_something_changed(self):
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        path = os.path.join(self.repo, "live", "news.json")
        self.assertTrue(live.save(self.conn, self.feeds, NOW, path))
        self.assertFalse(live.save(self.conn, self.feeds, later(1), path))
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["count"], 1)

    def test_the_page_prints_only_what_the_builder_gives(self):
        with open(os.path.join(REPO, "_layouts", "live.html"), encoding="utf-8") as fh:
            page = fh.read()
        self.hour({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.update["Later"] = self.moved("major")
        self.hour(self.second(), later(1))
        got = live.view(self.conn, self.feeds, later(1))
        e = got["days"][0]["entries"][0]
        for name, given in (("live", got), ("day", got["days"][0]), ("e", e), ("u", e["updates"][0]), ("s", e["sources"][0])):
            used = set(re.findall(r"(?<![\w.])%s\.(\w+)" % name, re.sub(r"{%- comment -%}.*?{%- endcomment -%}", "", page, flags=re.S)))
            self.assertLessEqual(used - {"html", "js", "css"}, set(given), name)
        # what the builder has not turned into html must be escaped here
        for field in ("e.title", "h.title", "s.domain", "h.domain", "s.url", "h.url"):
            self.assertNotRegex(page, r"{{ %s }}" % re.escape(field))


class HourlyTest(LiveCase):
    def run_live(self, now=NOW):
        self.path = os.path.join(self.repo, "live.json")
        with mock.patch.object(live.desk_sheet, "read_article", lambda u: ""), \
                mock.patch.object(live.step, "__defaults__", (lambda u: "",) + live.step.__defaults__[1:]):
            lane.run_live(self.conn, self.feeds, now, self.client, self.path, self.repo)
        row = self.conn.execute("SELECT detail FROM trouble WHERE kind='live'").fetchone()
        return row and row["detail"]

    def test_it_writes_the_page_and_counts_the_cost(self):
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.assertIsNone(self.run_live())
        self.assertTrue(os.path.exists(self.path))
        self.assertAlmostEqual(lane_health.month_usd(self.conn, NOW), 0.001 * len(self.questions))

    def test_only_its_own_questions_are_charged_to_it(self):
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.client.calls, self.client.usd = 50, 0.5
        self.run_live()
        self.assertAlmostEqual(lane_health.month_usd(self.conn, NOW), 0.001 * len(self.questions))

    def test_an_entry_and_its_marks_are_stored_together_or_not_at_all(self):
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        def crash(conn, rows, what, *_):
            if what == "used":            # the entry is written by then, its reports are not marked
                raise RuntimeError("a bug")
        with mock.patch.object(live, "_mark", side_effect=crash):
            self.assertIn("a bug", self.run_live())
        self.assertEqual(self.entries(), [])
        self.run_live(later(1))
        self.assertEqual(len(self.entries(later(1))), 1)

    def test_the_last_dollar_is_for_sorting_the_news(self):
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.client.month_usd = openrouter.MONTH_CAP - live.RESERVE
        self.assertIn("budget", self.run_live())
        self.assertEqual(self.questions, [])

    def test_its_trouble_is_noted_and_goes_no_further(self):
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        for fault in (openrouter.Down("gone"), RuntimeError("a bug")):
            self.down = {"choose": fault}
            self.assertIn(str(fault), self.run_live())
        self.down = {}
        self.assertIsNone(self.run_live(later(1)))

    def test_the_readers_lists_are_read(self):
        self.assertEqual(live.weights(self.repo), ((), ()))
        never, reduce = live.weights(REPO)
        self.assertIn("france24.com", reduce)
        self.assertEqual([d for d in never + reduce if not re.fullmatch(r"[a-z0-9.-]+", d)], [])


if __name__ == "__main__":
    unittest.main()
