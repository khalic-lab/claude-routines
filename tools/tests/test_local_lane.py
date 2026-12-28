"""Spec tests for the local lane, stage 1 (tools/local/{lane,mech,state}.py, tools/feeds.py entries).

Contract: a feed item is judged once, on first sight, whatever feed or GUID shows it again; an
item already old when first seen is history, not news; a shared URL, arXiv id or DOI settles
`same`, a shared title only when it is long and recent; two different papers are never a pair;
a refused feed is left alone for six hours; a feed list or a page that cannot be read costs that
feed only. No network and no model here: `fetch` is a stub.
"""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "local"))
import feeds as feedreader  # noqa: E402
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
        return lane.tick(self.conn, self.repo, self.feeds, now, fetch=fetch)

    def rows(self):
        return {r["title"]: dict(r) for r in self.conn.execute("SELECT * FROM items")}


class SeenOnceTest(LaneCase):
    def test_an_item_shown_again_is_not_judged_again(self):
        e = entry("Storm hits the coast", "https://a.org/1", hours_ago(1), "g1")
        self.assertEqual(self.tick({"a": ok(e)}), {"pending": 1})
        self.assertEqual(self.tick({"a": ok(e)}, NOW + dt.timedelta(hours=1)), {})

    def test_same_link_under_a_new_guid_title_or_feed_is_the_same_item(self):
        self.tick({"a": ok(entry("Storm hits", "https://a.org/1?utm_source=rss", hours_ago(1), "1#0"))})
        again = [entry("Storm hits: 3 hurt", "https://a.org/1", hours_ago(0), "1#1")]
        self.assertEqual(self.tick({"a": ok(*again), "b": ok(*again)}, NOW + dt.timedelta(hours=1)), {})

    def test_cross_listed_in_one_tick_is_stored_once(self):
        e = entry("A paper", "https://arxiv.org/abs/2612.01234", hours_ago(2))
        self.assertEqual(self.tick({"a": ok(e), "b": ok(dict(e))}), {"pending": 1})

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
        self.assertEqual(self.rows()["A journal article"]["status"], state.PENDING)

    def test_undated_items_are_history_on_the_first_poll_and_news_after(self):
        self.tick({"a": ok(entry("Was there", "https://a.org/1"))})
        self.tick({"a": ok(entry("Was there", "https://a.org/1"), entry("Appeared", "https://a.org/2"))},
                  NOW + dt.timedelta(hours=1))
        self.assertEqual({t: r["status"] for t, r in self.rows().items()},
                         {"Was there": state.STALE, "Appeared": state.PENDING})

    def test_new_version_of_an_arxiv_paper_is_not_news(self):
        self.tick({"a": ok(entry("P", "https://arxiv.org/abs/2601.00001", hours_ago(1), announce="replace"),
                           entry("Q", "https://arxiv.org/abs/2612.00001", hours_ago(1), announce="cross"))})
        self.assertEqual([self.rows()[t]["status"] for t in "PQ"], [state.STALE, state.PENDING])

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
        self.assertEqual(r["Paper"]["status"], state.PENDING)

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
        self.assertEqual(by_url, {"https://a.org/1": state.PENDING, "https://b.org/1": state.SAME})

    def test_short_recurring_title_never_matches(self):
        self.tick({"a": ok(entry("World News in Brief", "https://a.org/1", hours_ago(20)),
                           entry("World News in Brief", "https://a.org/2", hours_ago(2)))})
        self.assertEqual([r["status"] for r in self.conn.execute("SELECT * FROM items")],
                         [state.PENDING] * 2)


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
        self.assertEqual(got, {"pending": 1})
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
