#!/usr/bin/env python3
"""Spec tests for the homepage view layer in build_stories_feed.py (2026-09-24 day-edition page).

The page prints; the builder decides. These pin every decision the template no longer makes:
edition periods (the owner's "say which period it covers"), the front selection, editorial
headings and beat topics, headline punctuation, image eligibility, the days view the page slices
the board with, and the build stamp the page's freshness check compares.

The builder runs inside every writer sandbox at every fire, so the last class runs the real CLI
under `python3 -S` (no site-packages: PyYAML and friends cannot be imported) over sparse and odd
`_posts/` trees, and requires it never to raise.
"""
import datetime as dt
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("_bsf_views", os.path.join(TOOLS, "build_stories_feed.py"))
bsf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bsf)


def _posts_dir(names, body=None):
    """A temp _posts/ holding empty files with these names (filenames are all edition_dates reads)."""
    d = tempfile.mkdtemp()
    for n in names:
        with open(os.path.join(d, n), "w") as fh:
            fh.write(body if body is not None else "")
    return d


class EditionPeriodTest(unittest.TestCase):
    def period(self, date, stream, dates):
        return bsf.edition_period(date, stream, {stream: sorted(dates)})

    def test_weekly_desk_starts_the_day_after_its_previous_edition(self):
        self.assertEqual(self.period("2026-09-23", "science", ["2026-09-16", "2026-09-23"]),
                         ("2026-09-17", "2026-09-23"))

    def test_weekly_desk_is_capped_at_seven_days_across_a_gap(self):
        # previous Science edition three weeks back: the prompt still only covers "the past 7 days"
        self.assertEqual(self.period("2026-09-23", "science", ["2026-09-02", "2026-09-23"]),
                         ("2026-09-17", "2026-09-23"))

    def test_news_is_one_day_even_after_a_missed_day(self):
        self.assertEqual(self.period("2026-09-24", "news", ["2026-09-21", "2026-09-24"]),
                         ("2026-09-24", "2026-09-24"))

    def test_ai_ml_is_uncapped_since_its_last_edition(self):
        self.assertEqual(self.period("2026-09-22", "ai-ml", ["2026-09-18", "2026-09-22"]),
                         ("2026-09-19", "2026-09-22"))
        # a long silence stays uncapped: "since the last AI/ML edition"
        self.assertEqual(self.period("2026-09-22", "ai-ml", ["2026-08-30", "2026-09-22"]),
                         ("2026-08-31", "2026-09-22"))

    def test_first_ever_edition_starts_at_the_cap_or_on_the_day(self):
        self.assertEqual(self.period("2026-09-21", "science", ["2026-09-21"]), ("2026-09-15", "2026-09-21"))
        self.assertEqual(self.period("2026-09-22", "ai-ml", ["2026-09-22"]), ("2026-09-22", "2026-09-22"))
        self.assertEqual(self.period("2026-09-24", "news", []), ("2026-09-24", "2026-09-24"))

    def test_unknown_stream_is_uncapped(self):
        self.assertEqual(bsf.edition_period("2026-09-24", "radio", {"radio": ["2026-09-20"]}),
                         ("2026-09-21", "2026-09-24"))

    def test_later_editions_do_not_move_an_earlier_period(self):
        self.assertEqual(self.period("2026-09-16", "science", ["2026-09-09", "2026-09-16", "2026-09-23"]),
                         ("2026-09-10", "2026-09-16"))

    def test_the_caps_are_the_routine_prompts_windows(self):
        """PERIOD_CAP_DAYS mirrors "Coverage window: ..." in routines/src/<stream>.md; a prompt
        edit that changes the window must change the cap too."""
        want = {"news": "the last ~24 hours", "science": "the past 7 days", "weekend": "past 7 days",
                "ai-ml": "since the last AI/ML edition"}
        src = os.path.join(os.path.dirname(TOOLS), "routines", "src")
        for stream, phrase in want.items():
            with open(os.path.join(src, stream + ".md"), encoding="utf-8") as fh:
                self.assertIn("Coverage window: " + phrase, fh.read(), stream)
        self.assertEqual(bsf.PERIOD_CAP_DAYS,
                         {"news": 1, "science": 7, "weekend": 7, "ai-ml": None})

    def test_edition_dates_reads_writer_filenames_only(self):
        d = _posts_dir(["2026-09-23-science.md", "2026-09-16-science.md", "2026-09-20-evaluator.md",
                        "notes.md", "2026-09-24-news.md"])
        try:
            self.assertEqual(bsf.edition_dates(d), {"science": ["2026-09-16", "2026-09-23"],
                                                    "news": ["2026-09-24"]})
        finally:
            shutil.rmtree(d)


class PeriodViewTest(unittest.TestCase):
    def test_shapes(self):
        self.assertEqual(bsf.period_view("2026-09-24", "2026-09-24"),
                         {"start": "2026-09-24", "end": "2026-09-24", "start_text": "",
                          "end_text": "24 Sep", "label": "24 Sep"})
        self.assertEqual(bsf.period_view("2026-09-17", "2026-09-23")["label"], "17–23 Sep")
        self.assertEqual(bsf.period_view("2026-09-17", "2026-09-23")["start_text"], "17")
        self.assertEqual(bsf.period_view("2026-08-29", "2026-09-04")["label"], "29 Aug–4 Sep")
        self.assertEqual(bsf.period_view("2025-12-29", "2026-01-04")["label"], "29 Dec 2025–4 Jan")


def _story(date, imp, stream="news", topics=("world",), headline="h", url="https://example.com/a",
           topic_label="World"):
    return {"kind": "story", "date": date, "importance": imp, "stream": stream, "topics": list(topics),
            "headline": headline, "url": url, "topic_label": topic_label, "sid": "st-%012d" % abs(hash((date, imp, headline)) % 10 ** 12)}


class SelectFrontTest(unittest.TestCase):
    def test_lead_first_then_leads_and_features_in_board_order(self):
        b = [_story("2026-09-24", 1, headline="brief"),
             _story("2026-09-23", 3, headline="lead"), _story("2026-09-23", 2, headline="f1"),
             _story("2026-09-23", 2, headline="f2"), _story("2026-09-23", 2, headline="f3"),
             _story("2026-09-23", 2, headline="f4")]
        self.assertEqual(bsf.select_front(b), [1, 2, 3, 4])

    def test_no_lead_takes_the_first_story(self):
        b = [_story("2026-09-24", 2, headline="a"), _story("2026-09-24", 2, headline="b"),
             _story("2026-09-24", 1, headline="c"), _story("2026-09-24", 2, headline="d"),
             _story("2026-09-24", 2, headline="e")]
        self.assertEqual(bsf.select_front(b), [0, 1, 3, 4])

    def test_too_few_leads_and_features_briefs_fill_in(self):
        b = [_story("2026-09-24", 3, headline="lead"), _story("2026-09-24", 1, headline="b1"),
             _story("2026-09-23", 1, headline="b2"), _story("2026-09-23", 2, headline="f")]
        self.assertEqual(bsf.select_front(b), [0, 3, 1, 2])

    def test_walks_back_only_until_the_window_is_full(self):
        b = [_story("2026-09-24", 3), _story("2026-09-24", 2, headline="x"), _story("2026-09-24", 2, headline="y"),
             _story("2026-09-24", 2, headline="z"), _story("2026-09-23", 3, headline="older lead")]
        self.assertEqual(bsf.select_front(b), [0, 1, 2, 3])

    def test_single_date_and_empty_boards(self):
        self.assertEqual(bsf.select_front([_story("2026-09-24", 1)]), [0])
        self.assertEqual(bsf.select_front([]), [])


class BuildViewsTest(unittest.TestCase):
    def setUp(self):
        self.posts = _posts_dir(["2026-09-16-science.md", "2026-09-23-science.md", "2026-09-23-news.md",
                                 "2026-09-22-news.md", "2026-09-22-ai-ml.md", "2026-09-18-ai-ml.md"])
        self.addCleanup(shutil.rmtree, self.posts)
        self.topics = [{"key": k, "label": k.title(), "color": "#000", "count": 1}
                       for k in ("science", "health", "world", "ai-ml", "switzerland")]
        self.board = [
            _story("2026-09-23", 3, "science", ("science", "health"), "lead", "https://www.nature.com/x", "Science"),
            _story("2026-09-23", 2, "news", ("world",), "news one", "https://www.srf.ch/y"),
            _story("2026-09-23", 2, "science", ("science",), "paper", "https://arxiv.org/abs/1", "Science"),
            _story("2026-09-23", 1, "news", ("switzerland",), "brief", "https://www.srf.ch/z"),
            _story("2026-09-22", 2, "ai-ml", ("ai-ml",), "model", "https://doi.org/10.1/abc"),
            _story("2026-09-22", 2, "news", ("world",), "news two", ""),
        ]
        self.views = bsf.build_views(self.board, "2026-09-23", self.topics, posts_dir=self.posts)

    def test_every_item_carries_its_edition_and_period(self):
        for it in self.board:
            self.assertEqual(it["edition"], "%s-%s" % (it["date"], it["stream"]))
            self.assertEqual(it["period"]["end"], it["date"])
            self.assertLessEqual(it["period"]["start"], it["period"]["end"])
        sci = self.board[0]["period"]
        self.assertEqual((sci["start"], sci["label"]), ("2026-09-17", "17–23 Sep"))
        self.assertEqual(self.board[4]["period"]["label"], "19–22 Sep")

    def test_story_render_fields(self):
        lead, news1, paper, brief, doi, nourl = self.board
        self.assertEqual((lead["tier"], lead["tier_label"]), ("lead", "Lead"))
        self.assertEqual(brief["tier"], "brief")
        self.assertTrue(lead["unfurl"])
        self.assertFalse(paper["unfurl"], "arXiv og:image is its logo")
        self.assertFalse(doi["unfurl"], "doi.org resolves to a publisher badge")
        self.assertFalse(brief["unfurl"], "briefs carry no image")
        self.assertFalse(nourl["unfurl"])
        # round 3 (2026-10-25): nothing boots open (R33 was agent-made) and the page adds no
        # terminal period to a headline (the writers' prompts ban one), so neither field exists
        for it in (lead, news1, doi, brief):
            self.assertNotIn("boot_open", it)
            self.assertNotIn("hl_dot", it)

    def test_desk_tag_only_on_multi_desk_days_and_only_when_it_says_something(self):
        lead, news1, paper, brief, doi, nourl = self.board
        self.assertFalse(lead["show_desk"], "Science desk on a Science beat says nothing")
        self.assertTrue(news1["show_desk"])
        self.assertTrue(doi["show_desk"])

    def test_days_view_slices_the_board(self):
        days = self.views["days"]
        self.assertEqual([d["date"] for d in days], ["2026-09-23", "2026-09-22"])
        flat = []
        for d in days:
            sl = self.board[d["first"]:d["first"] + d["count"]]
            self.assertTrue(all(it["date"] == d["date"] for it in sl))
            flat += sl
        self.assertEqual(flat, self.board)
        d0 = days[0]
        self.assertEqual((d0["label_long"], d0["label_short"]), ("Wednesday 23 September", "Wed 23 Sep"))
        self.assertEqual([s["key"] for s in d0["streams"]], ["science", "news"])
        self.assertEqual((d0["n_stories"], d0["n_front"]), (4, 3))
        self.assertTrue(d0["multi_desk"])

    def test_front(self):
        # 23 Sep holds only three leads/features, so the window walks back to 22 Sep and takes its
        # first feature before the 23 Sep brief (briefs fill in only when there are too few)
        f = self.views["front"]
        self.assertEqual(f["items"], [0, 1, 2, 4])
        self.assertTrue(all(self.board[i]["on_front"] for i in f["items"]))
        self.assertFalse(self.board[3]["on_front"])
        self.assertFalse(self.board[5]["on_front"])
        self.assertEqual((f["date"], f["date_label"], f["older"]), ("2026-09-23", "Wed 23 Sep", ["Tue 22 Sep"]))

    def test_beats_count_the_board(self):
        beats = {b["key"]: b["count"] for b in self.views["beats"]}
        self.assertEqual((beats["science"], beats["health"], beats["world"]), (2, 1, 2))

    def test_an_empty_board_does_not_raise(self):
        v = bsf.build_views([], None, [], posts_dir=self.posts)
        self.assertEqual((v["days"], v["front"]["items"], v["front"]["reserve"]), ([], [], []))


class BuildStampTest(unittest.TestCase):
    def posts(self, files):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        for name, fm in files.items():
            with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
                fh.write(fm)
        return d

    def test_newest_writer_edition_wins_across_offsets_and_forms(self):
        d = self.posts({
            "2026-09-23-science.md": "---\ntitle: x\ndate: 2026-09-23T17:16:47+02:00\n---\nbody\n",
            "2026-09-24-news.md": "---\ndate: 2026-09-24 10:30:00 +0000\n---\n",        # 12:30 +02:00
            "2026-09-24-weekend.md": "---\ndate: 2026-09-24T12:21:02+02:00\n---\n",
            "2026-09-24-sports.md": "---\ndate: 2026-09-24T13:00:00+02:00\n---\n",      # a retired desk
            "2026-09-25-evaluator.md": "---\ndate: 2026-09-25T09:00:00+02:00\n---\n",   # not a writer
        })
        self.assertEqual(bsf.build_stamp(d), "2026-09-24T10:30:00+00:00")
        self.assertEqual(bsf.build_stamp(d), bsf.build_stamp(d), "input-derived, so stable")

    def test_odd_front_matter_never_raises(self):
        d = self.posts({
            "2026-09-24-news.md": "no front matter at all\ndate: 2026-09-30T00:00:00Z\n",
            "2026-09-23-news.md": "---\ntitle: missing date\n---\n",
            "2026-09-22-news.md": "---\ndate: not-a-date\n---\n",
            "2026-09-21-news.md": "---\ndate: 2026-09-21T08:00:00Z\n---\n",
            "2026-09-20-news.md": "---\ndate: '2026-09-20'\n---\n",
            "2026-09-19-news.md": b"\xff\xfe---\n".decode("latin-1"),
        })
        self.assertEqual(bsf.build_stamp(d), "2026-09-21T08:00:00+00:00")
        self.assertEqual(bsf.build_stamp(self.posts({})), "")


class SandboxCliTest(unittest.TestCase):
    """The real CLI, as a writer sandbox runs it, under `python3 -S` (no site-packages), over odd
    trees. It must exit 0 and write a feed whose views are well-formed."""

    NEWS = ("---\nlayout: single\ntitle: \"News\"\n%s---\n\n## World\n\n"
            "- **Federal Council signs the dispatch.** The government forwarded the package to "
            "Parliament for ratification. [Reuters](https://www.admin.ch/a.html)\n")
    COMMENTARY_ONLY = ("---\ndate: 2026-09-23T10:00:00+02:00\n---\n\n## Why it matters\n\n"
                      "**A take.** With no stories in the edition, it has nothing to comment on.\n")

    def run_cli(self, posts):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        for rel in ("build_stories_feed.py", "build_stats.py", os.path.join("store", "store.py")):
            os.makedirs(os.path.dirname(os.path.join(root, "tools", rel)), exist_ok=True)
            shutil.copy(os.path.join(TOOLS, rel), os.path.join(root, "tools", rel))
        os.makedirs(os.path.join(root, "_posts"))
        os.makedirs(os.path.join(root, "_data"))
        for name, text in posts.items():
            with open(os.path.join(root, "_posts", name), "w", encoding="utf-8") as fh:
                fh.write(text)
        out = os.path.join(root, "_data", "homefeed.json")
        r = subprocess.run([sys.executable, "-S", os.path.join(root, "tools", "build_stories_feed.py"),
                            "--out", out], capture_output=True, text=True, cwd=root)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(out, encoding="utf-8") as fh:
            return json.load(fh)

    def test_python_minus_s_really_hides_site_packages(self):
        r = subprocess.run([sys.executable, "-S", "-c", "import yaml"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0, "PyYAML must be unimportable under -S for this class to mean anything")

    def test_single_post(self):
        feed = self.run_cli({"2026-09-24-news.md": self.NEWS % "date: 2026-09-24T12:00:00+02:00\n"})
        self.assertEqual(len(feed["board"]), 1)
        self.assertEqual(len(feed["days"]), 1)
        self.assertEqual(feed["front"]["items"], [0])
        self.assertEqual(feed["board"][0]["period"]["label"], "24 Sep")
        self.assertEqual(feed["build_stamp"], "2026-09-24T12:00:00+02:00")
        self.assertEqual(feed["count_line"], "1 story · 1 day")

    def test_post_without_a_date_front_matter(self):
        feed = self.run_cli({"2026-09-24-news.md": self.NEWS % ""})
        self.assertEqual(len(feed["board"]), 1)
        self.assertEqual(feed["build_stamp"], "")

    def test_a_retelling_keeps_the_read_id_of_the_card_it_supersedes(self):
        # 2026-10-03: the Weekend re-told an AI/ML story under '{#st-ataraxos}'; the newer telling
        # replaced the AI/ML card by url and the reader's read mark no longer matched it
        url = "https://www.nature.com/articles/s41586-026-11036-y"
        feed = self.run_cli({
            "2026-10-02-ai-ml.md": ("---\ndate: 2026-10-02T12:00:00+02:00\n---\n\n## Models\n\n"
                                    '- <a id="st-1" class="st-a"></a>**AI cracks Stratego.** '
                                    "An academic team beat the best human. ([Nature](%s))\n" % url),
            "2026-10-03-weekend.md": ("---\ndate: 2026-10-03T10:00:00+02:00\n---\n\n## Papers\n\n"
                                      "### AI reaches superhuman Stratego {#st-ataraxos}\n"
                                      "An academic team beat the best human. ([Nature](%s))\n" % url),
        })
        cards = [s for s in feed["stories"] if s["url"] == url]
        self.assertEqual([c["stream"] for c in cards], ["weekend"])
        spec = importlib.util.spec_from_file_location("store_for_sid", os.path.join(TOOLS, "store", "store.py"))
        store = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(store)
        self.assertEqual(cards[0]["sid"], store.story_id(url))

    def test_a_commentary_only_post_and_an_empty_tree(self):
        feed = self.run_cli({"2026-09-23-science.md": self.COMMENTARY_ONLY})
        self.assertEqual((feed["board"], feed["days"], feed["front"]["items"]), ([], [], []))
        feed = self.run_cli({})
        self.assertEqual((feed["board"], feed["days"], feed["edition_label"]), ([], [], ""))


if __name__ == "__main__":
    unittest.main()


class FrontReserveTest(unittest.TestCase):
    """The Unread front refills in select_front rounds; round 0 IS today's front."""

    def board(self):
        b = []
        for d in ("2026-09-25", "2026-09-24", "2026-09-23"):
            b += [_story(d, 3, headline="%s lead" % d), _story(d, 2, headline="%s f1" % d),
                  _story(d, 2, headline="%s f2" % d), _story(d, 1, headline="%s b1" % d),
                  _story(d, 2, headline="%s f3" % d), _story(d, 1, headline="%s b2" % d)]
        return b

    def test_round_zero_is_the_front_and_nothing_repeats(self):
        b = self.board()
        r = bsf.front_reserve(b)
        self.assertEqual(r[:4], bsf.select_front(b))
        self.assertEqual(len(r), len(set(r)))
        self.assertTrue(all(b[i]["kind"] == "story" for i in r))
        self.assertEqual(r[4:8], bsf.select_front(b, exclude=set(r[:4])))

    def test_depth_is_capped_at_four_rounds(self):
        b = [_story("2026-09-%02d" % (25 - k // 5), 2, headline="s%d" % k) for k in range(40)]
        r = bsf.front_reserve(b)
        self.assertEqual(len(r), 4 * bsf.FRONT_N)
        self.assertEqual(bsf.FRONT_RESERVE_ROUNDS, 4)
        self.assertEqual(bsf.front_reserve(b[:6]), bsf.front_reserve(b[:6], rounds=10))   # runs dry: fewer

    def test_views_emit_the_reserve(self):
        b = self.board()
        posts = _posts_dir(["2026-09-25-news.md"])
        self.addCleanup(shutil.rmtree, posts)
        v = bsf.build_views(b, "2026-09-25", [], posts_dir=posts)
        f = v["front"]
        self.assertEqual(f["reserve"][:4], f["items"])
        self.assertTrue(all(b[i].get("in_reserve") for i in f["reserve"][4:]))
        self.assertFalse(any(b[i].get("in_reserve") for i in f["items"]))

    def test_empty_board(self):
        self.assertEqual(bsf.front_reserve([]), [])
        v = bsf.build_views([], None, [], posts_dir=_posts_dir([]))
        self.assertEqual(v["front"]["reserve"], [])

    def test_no_superseded_story(self):
        """A story re-cited by a newer edition is superseded in load_recent; the reserve works on
        the board after that pass, so only the newer telling can be in it."""
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        os.makedirs(os.path.join(root, "_posts"))
        os.makedirs(os.path.join(root, "index", "stories"))
        line = "- **%s.** A body long enough to be the prose of the story, and then some more. [SRF, %s](https://srf.ch/same)\n"
        for d, h in (("2026-09-24", "Older telling"), ("2026-09-25", "Newer telling")):
            with open(os.path.join(root, "_posts", "%s-news.md" % d), "w") as fh:
                fh.write("---\ntitle: x\n---\n\n## World\n\n" + line % (h, d) +
                         "- **Other %s.** Another body that is certainly long enough to be kept. [DW, %s](https://dw.com/%s)\n" % (d, d, d))
        saved = (bsf.ROOT, bsf.POSTS_DIR, bsf.INDEX_DIR)
        bsf.ROOT, bsf.POSTS_DIR, bsf.INDEX_DIR = root, os.path.join(root, "_posts"), os.path.join(root, "index", "stories")
        try:
            import contextlib, io
            with contextlib.redirect_stdout(io.StringIO()):
                stories, max_date, _ = bsf.load_recent(14)
            board = bsf.build_board(stories, max_date)
            reserve = bsf.front_reserve(board)
        finally:
            bsf.ROOT, bsf.POSTS_DIR, bsf.INDEX_DIR = saved
        heads = [board[i]["headline"] for i in reserve]
        self.assertIn("Newer telling", heads)
        self.assertNotIn("Older telling", heads)
        self.assertEqual(len(reserve), 3)


class EventLabelTest(unittest.TestCase):
    def test_a_day_dated_event_before_the_period(self):
        self.assertEqual(bsf.event_label("2026-09-16", "2026-09-17", "2026-09-23"), "Happened 16 Sep")
        self.assertEqual(bsf.event_label("2025-12-30", "2026-01-02", "2026-01-02"), "Happened 30 Dec 2025")

    def test_inside_the_period_on_its_start_or_in_the_future(self):
        self.assertEqual(bsf.event_label("2026-09-17", "2026-09-17", "2026-09-23"), "")
        self.assertEqual(bsf.event_label("2026-09-20", "2026-09-17", "2026-09-23"), "")
        self.assertEqual(bsf.event_label("2026-09-27", "2026-09-17", "2026-09-23"), "")

    def test_month_only_missing_and_malformed(self):
        for ev in ("2026-09", "2026", "", None, "2026-02-30", "16 Sep 2026"):
            self.assertEqual(bsf.event_label(ev, "2026-09-17", "2026-09-23"), "", ev)

    def test_views_put_it_on_the_stories(self):
        posts = _posts_dir(["2026-09-16-science.md", "2026-09-23-science.md"])
        self.addCleanup(shutil.rmtree, posts)
        b = [_story("2026-09-23", 2, "science", headline="old event"), _story("2026-09-23", 2, "science", headline="in span"),
             _story("2026-09-23", 2, "science", headline="no date")]
        b[0]["event_date"], b[1]["event_date"] = "2026-09-16", "2026-09-20"
        bsf.build_views(b, "2026-09-23", [], posts_dir=posts)
        self.assertEqual([it.get("event_label") for it in b], ["Happened 16 Sep", "", ""])
