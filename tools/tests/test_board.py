#!/usr/bin/env python3
"""The board's order, and the guard on what may be on it.

The desks used to write opinion sections ("Why it matters", "Cross-cutting threads") that the
homepage printed as "AI editorial" cards. The owner had them removed on 2026-12-29 ("kill the
éditoriales completely"). Older posts still hold the sections, so the builder must keep
skipping them, and nothing may bring the cards back: not the feed, the page, or a writer's prompt.
"""
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(TOOLS)
spec = importlib.util.spec_from_file_location(
    "_bsf", os.path.join(TOOLS, "build_stories_feed.py"))
bsf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bsf)


def _read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
        return fh.read()


class BuildBoardTest(unittest.TestCase):
    """`feed["board"]` is one ranked sequence: date, then tier, then the desk's own order."""

    def _story(self, date, imp, name):
        return {"date": date, "importance": imp, "headline": name, "stream": "news"}

    def _board(self, stories, max_date):
        return bsf.build_board(list(stories), max_date)

    def test_position_is_stable_inside_a_date_and_tier(self):
        stories = [self._story("2026-07-26", 2, "first"), self._story("2026-07-26", 2, "second"),
                   self._story("2026-07-26", 2, "third")]
        board = self._board(stories, "2026-07-26")
        self.assertEqual([it["headline"] for it in board], ["first", "second", "third"])

    def test_age_days_is_a_clamped_bucket(self):
        stories = [self._story("2026-07-26", 2, "a"), self._story("2026-07-25", 2, "b"),
                   self._story("2026-07-01", 2, "c")]
        board = self._board(stories, "2026-07-26")
        self.assertEqual([it["age_days"] for it in board], [0, 1, bsf.AGE_MAX])

    def test_daybreak_marks_every_date_block_start_exactly_once(self):
        stories = [self._story("2026-07-26", 2, "a"), self._story("2026-07-26", 1, "b"),
                   self._story("2026-07-25", 2, "c"), self._story("2026-07-20", 2, "d")]
        board = self._board(stories, "2026-07-26")
        flags = [bool(it["daybreak"]) for it in board]
        runs = sum(1 for i, it in enumerate(board)
                   if i == 0 or it["date"] != board[i - 1]["date"])
        self.assertEqual(sum(flags), runs)
        self.assertTrue(flags[0])


class NoEditorialsTest(unittest.TestCase):
    POST = """---
title: Science
date: 2026-12-23T12:00:00+01:00
---

## Physics

- **A trapped ion clock sets a record.** The team compared two clocks for a month and found no drift. [Nature, 22 Dec 2026](https://nature.test/clock)
  *Why it matters:* it is the most exact frequency comparison so far.

## \U0001f9e0 Why it matters

**OPINIONMARK the same data can support more than one story.** A view on the week.

- **OPINIONMARK a sourced bullet of comment.** Still a view. [Nature, 22 Dec 2026](https://opinion.test/a)

## Cross-cutting threads

- OPINIONMARK a plain sourced bullet of comment that is long enough to look like a story. [Nature, 22 Dec 2026](https://opinion.test/b)
"""

    def _feed(self):
        root = tempfile.mkdtemp(prefix="no-ed-")
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        for rel in ("build_stories_feed.py", "build_stats.py", os.path.join("store", "store.py")):
            dst = os.path.join(root, "tools", rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(os.path.join(TOOLS, rel), dst)
        for d in ("_posts", "_data", os.path.join("index", "stories")):
            os.makedirs(os.path.join(root, d), exist_ok=True)
        with open(os.path.join(root, "_posts", "2026-12-23-science.md"), "w", encoding="utf-8") as fh:
            fh.write(self.POST)
        subprocess.run([sys.executable, os.path.join(root, "tools", "build_stories_feed.py")],
                       check=True, capture_output=True, cwd=root)
        with open(os.path.join(root, "_data", "homefeed.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def test_an_old_posts_opinion_sections_reach_nothing(self):
        feed = self._feed()
        self.assertEqual([it["kind"] for it in feed["board"]], ["story"])
        self.assertEqual([it["url"] for it in feed["board"]], ["https://nature.test/clock"])
        self.assertNotIn("OPINIONMARK", json.dumps(feed))
        self.assertNotIn("editorial", json.dumps(feed).lower())
        self.assertEqual(sorted(feed["front"]), ["date", "date_label", "items", "n", "older", "reserve"])

    def test_a_storys_own_why_line_stays(self):
        self.assertIn("most exact frequency comparison", self._feed()["board"][0]["why"])

    def test_the_headings_are_recognised_whatever_their_marks(self):
        for h in ("Why it matters", "\U0001f9e0 Why it matters", "\U0001f9e0 Cross-cutting threads", "Cross cutting threads"):
            self.assertTrue(bsf._is_commentary_section(h), h)
        for h in ("Physics", "Why it matters for Switzerland", "", None):
            self.assertFalse(bsf._is_commentary_section(h), h)

    def test_the_page_has_no_place_for_one(self):
        paths = ["_layouts/home.html"]
        for pat in ("_includes/home/*.html", "assets/css/*.css", "assets/js/*.js"):
            paths += [os.path.relpath(p, REPO) for p in glob.glob(os.path.join(REPO, pat))]
        self.assertGreater(len(paths), 20)
        for rel in paths:
            src = _read(rel)
            if rel.endswith("hiw.html"):
                src = re.sub(r"memory and editorial gate", "", src)       # the pipeline drawing's gate
            if rel.endswith("state.js"):
                src = src.replace("homeUnread:v1 (editorials, removed 2026-12-29)", "")
            self.assertNotRegex(src, r"(?i)editorial|desk[\u2019']s view|\bed__|edchip", rel)

    def test_no_writer_is_asked_for_one(self):
        for slug in ("news", "ai-ml", "science", "weekend", "sports"):
            src = _read("routines/%s.md" % slug)
            for h in re.findall(r"^#+ .*$", src, re.M):
                self.assertFalse(bsf._is_commentary_section(h.lstrip("# ")), "%s: %s" % (slug, h))
            self.assertNotRegex(src, r"(?i)cross-cutting", slug)
        for slug in ("science", "weekend", "sports"):
            self.assertRegex(_read("routines/src/%s.md" % slug), r"No editorial[:,]", slug)


if __name__ == "__main__":
    unittest.main()
