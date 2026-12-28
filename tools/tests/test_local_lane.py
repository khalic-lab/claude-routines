"""Spec tests for the local lane (tools/local/{lane,mech,state,judge}.py, tools/feeds.py entries).

Contract: a feed item is judged once, on first sight, whatever feed or GUID shows it again; an
item already old when first seen is history, not news; a shared URL, arXiv id or DOI settles
`same`, a shared title only when it is long and recent; two different papers are never a pair;
a refused feed is left alone for six hours; a feed that cannot be read costs that feed only.
The model is asked only about pairs at or above the cut-off, nearest first, three at most, and not
again after a `same`; whatever cannot be settled counts as new and says so; a model that is not
loaded is never asked. No network, no embedder and no model here: all three are stubs.
"""
import datetime as dt
import json
import math
import os
import struct
import sys
import tempfile
import unittest
import urllib.error

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "local"))
import feeds as feedreader  # noqa: E402
import judge  # noqa: E402
import lane  # noqa: E402
import mech  # noqa: E402
import state  # noqa: E402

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
                         ask=self.ask, ready=self.ready)

    def embed(self, rows):
        """"Base" is the first axis; a near title leans on it by its cosine; each text has an axis
        of its own for the rest."""
        out = {}
        for ref, text in rows:
            self.embedded.append(ref)
            v = [0.0] * 768
            title = text.split(". ")[0]
            c = 1.0 if title == "Base" else self.near.get(title, 0.0)
            v[0], v[len(self.embedded)] = c, math.sqrt(1 - c * c)
            out[ref] = struct.pack("<768e", *v)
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


class StaleTest(LaneCase):
    def test_window_default_and_per_feed(self):
        self.feeds["b"]["window_hours"] = 168
        old = hours_ago(72)
        self.tick({"a": ok(entry("Old news", "https://a.org/1", old)),
                   "b": ok(entry("A journal article", "https://b.org/1", old))})
        self.assertEqual(self.rows()["Old news"]["status"], state.STALE)
        self.assertEqual(self.rows()["A journal article"]["status"], state.NEW)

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


class IdentityTest(LaneCase):
    def test_same_doi_in_a_later_item_settles_same(self):
        self.tick({"a": ok(entry("Paper", "https://j.org/doi/10.1073/pnas.123?af=R", hours_ago(5)),
                           entry("Magazine piece", "https://a.org/9", hours_ago(1),
                                 summary="Published as doi:10.1073/pnas.123."))})
        r = self.rows()
        self.assertEqual(r["Magazine piece"]["status"], state.SAME)
        self.assertEqual(r["Magazine piece"]["match"], "i:%d" % r["Paper"]["id"])
        self.assertEqual(r["Paper"]["status"], state.NEW)

    def test_matches_a_published_story_by_url(self):
        self.publish("2026-12-27", "news", id="s1", headline="Cup final", url="https://www.a.org/cup/")
        self.tick({"a": ok(entry("Final: who won", "https://a.org/cup", hours_ago(3)))})
        self.assertEqual(self.rows()["Final: who won"]["match"], "s:s1")

    def test_long_title_matches_within_48_hours_only(self):
        t = "Parliament votes to extend the winter energy support scheme"
        self.publish("2026-12-20", "news", id="s1", headline=t, url="https://x.org/1")
        self.tick({"a": ok(entry(t, "https://a.org/1", hours_ago(10))),
                   "b": ok(entry(t.upper() + "!", "https://b.org/1", hours_ago(2)))})
        by_url = {r["url"]: r["status"] for r in self.conn.execute("SELECT * FROM items")}
        self.assertEqual(by_url, {"https://a.org/1": state.NEW, "https://b.org/1": state.SAME})

    def test_short_recurring_title_never_matches(self):
        self.tick({"a": ok(entry("World News in Brief", "https://a.org/1", hours_ago(20)),
                           entry("World News in Brief", "https://a.org/2", hours_ago(2)))})
        self.assertEqual([r["status"] for r in self.conn.execute("SELECT * FROM items")],
                         [state.NEW] * 2)


class CompareTest(LaneCase):
    """Stages 2 and 3. "Base" is the earlier item in every case."""

    def second_tick(self, *entries, **kw):
        self.tick({"a": ok(entry("Base", "https://a.org/base", hours_ago(5)))})
        self.asked.clear()
        self.tick({"b": ok(*entries)}, NOW + dt.timedelta(hours=kw.get("after", 1)))
        return self.rows()

    def test_nothing_close_is_new_without_the_model(self):
        self.near = {"Far": 0.71}
        r = self.second_tick(entry("Far", "https://b.org/1", hours_ago(1)))["Far"]
        self.assertEqual((r["status"], r["stage"], r["unjudged"]), (state.NEW, "embeddings", 0))
        self.assertEqual(self.asked, [])
        self.assertAlmostEqual(r["score"], 0.71, places=2)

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
        self.assertEqual((self.asked, r["status"], r["unjudged"]), ([], state.NEW, 1))

    def test_after_the_model_goes_down_nothing_more_is_asked(self):
        self.near = {"Near 1": 0.8, "Near 2": 0.8}
        self.labels = {("Base", "Near 1"): judge.Verdict(None, 1.0, None, True, "refused")}
        r = self.second_tick(entry("Near 1", "https://b.org/1", hours_ago(2)),
                             entry("Near 2", "https://b.org/2", hours_ago(1)))
        self.assertEqual(self.asked, [("Base", "Near 1")])
        self.assertEqual([r[t]["unjudged"] for t in ("Near 1", "Near 2")], [1, 1])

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

    def test_no_embedder_means_new_and_unjudged(self):
        def broken(rows):
            raise RuntimeError("no uv")
        self.embed = broken
        self.tick({"a": ok(entry("Base", "https://a.org/1", hours_ago(1)))})
        self.assertEqual((self.rows()["Base"]["status"], self.rows()["Base"]["unjudged"]), (state.NEW, 1))

    def test_what_exceeds_the_model_budget_waits_for_the_next_tick(self):
        self.near = {"Near 1": 0.8, "Near 2": 0.8}
        self.labels = {("Base", "Near 1"): judge.Verdict("same", lane.MODEL_BUDGET + 1, "m", False, None)}
        r = self.second_tick(entry("Near 1", "https://b.org/1", hours_ago(2)),
                             entry("Near 2", "https://b.org/2", hours_ago(1)))
        self.assertEqual([r[t]["status"] for t in ("Near 1", "Near 2")], [state.SAME, state.PENDING])
        self.tick({}, NOW + dt.timedelta(hours=2))
        self.assertEqual(self.rows()["Near 2"]["status"], state.NEW)

    def test_a_vector_is_computed_once(self):
        self.second_tick(entry("Other", "https://b.org/1", hours_ago(1)))
        self.assertEqual(len(self.embedded), len(set(self.embedded)))

    def test_every_pair_judged_is_on_record(self):
        self.near, self.labels = {"Near": 0.8}, {("Base", "Near"): "development"}
        self.second_tick(entry("Near", "https://b.org/1", hours_ago(1)))
        d = [dict(r) for r in self.conn.execute("SELECT * FROM decisions")]
        self.assertEqual([(x["label"], x["model"]) for x in d], [("development", "m")])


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

    def test_a_cut_off_answer_is_asked_again_with_more_room(self):
        budgets = []

        def post(body):
            budgets.append(body["max_tokens"])
            return self.reply("", "length") if len(budgets) == 1 else self.reply('{"label":"different"}')
        self.assertEqual(judge.ask(self.A, self.B, post=post).label, "different")
        self.assertEqual(budgets, list(judge.MAX_TOKENS))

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

    def test_a_changed_address_starts_afresh(self):
        self.tick({"a": answer("404")})
        self.feeds["a"]["url"] = "https://a.org/new"
        self.calls.clear()
        self.tick({}, NOW + dt.timedelta(hours=1))
        self.assertIn(("https://a.org/new", {}), self.calls)

    def test_children_do_not_inherit_the_shells_certificate_settings(self):
        os.environ["CURL_CA_BUNDLE"] = "/nowhere.pem"
        self.addCleanup(os.environ.pop, "CURL_CA_BUNDLE", None)
        self.assertNotIn("CURL_CA_BUNDLE", lane.clean_env())
        self.assertIn("PATH", lane.clean_env())

    def test_final_response_headers_win_after_a_redirect(self):
        raw = "HTTP/2 301\r\netag: \"old\"\r\n\r\nHTTP/2 200\r\nETag: \"new\"\r\nLast-Modified: X\r\n\r\n"
        self.assertEqual(lane._last_headers(raw), {"etag": '"new"', "last-modified": "X"})


class FeedListTest(unittest.TestCase):
    def test_the_shipped_list_is_well_formed(self):
        path = os.path.join(os.path.dirname(TOOLS), "sources", "feeds.yml")
        with open(path, encoding="utf-8") as fh:
            table = lane.registry.yaml_load(fh.read())["feeds"]
        for name, f in table.items():
            self.assertTrue(f["url"].startswith("https://"), name)
            self.assertTrue(f["domain"] and f["streams"], name)
            self.assertIn(f["lang"], ("en",), name)
            self.assertTrue(f.get("enabled", True) or f.get("note"), name + ": say why it is off")
        self.assertEqual(len({f["url"] for f in table.values()}), len(table), "one entry per address")
        self.assertTrue(set(lane.load_feeds(path)) < set(table), "disabled feeds are not polled")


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

    def test_description_wins_over_full_content(self):
        e = self._read('<rss><item><title>T</title><link>https://s.org/1</link><encoded>&lt;p&gt;Whole'
                       ' article&lt;/p&gt;</encoded><description>Short</description></item></rss>')[0]
        self.assertEqual(e["summary"], "Short")


if __name__ == "__main__":
    unittest.main()
