"""The hosted models (tools/local/openrouter.py), the lane's choice between them and the Mac's
(lane.run_tick), and what it writes and alerts about its own health. Nothing here uses the network."""
import argparse
import contextlib
import datetime as dt
import importlib.util
import io
import json
import math
import os
import sqlite3
import struct
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "tools", "local"))
import judge  # noqa: E402
import lane  # noqa: E402
import lane_health  # noqa: E402
import openrouter  # noqa: E402
import state  # noqa: E402
import topics  # noqa: E402

_spec = importlib.util.spec_from_file_location("health_lane", os.path.join(REPO, "tools", "health", "lane.py"))
alerts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(alerts)

NOW = dt.datetime(2026, 12, 29, 14, 17, tzinfo=dt.timezone.utc)
DIM = lane.embedder.DIM


def http(code):
    return urllib.error.HTTPError("https://x", code, "no", {}, io.BytesIO(b""))


def said(text, cost=0.001):
    return {"model": "real", "choices": [{"message": {"content": text}, "finish_reason": "stop"}], "usage": {"cost": cost}}


def vectors(body, first=2.0):
    return {"data": [{"index": i, "embedding": [first] + [0.0] * (DIM - 1)} for i in range(len(body["input"]))][::-1],
            "usage": {"cost": 0.0001}}


class ClientTest(unittest.TestCase):
    def client(self, *answers, **kw):
        self.sent, self.slept, answers = [], [], list(answers)

        def send(path, body, key):
            self.sent.append((path, body, key))
            got = answers.pop(0) if len(answers) > 1 else answers[0]
            if isinstance(got, Exception):
                raise got
            return got(body) if callable(got) else got
        return openrouter.Client(send=send, key=kw.pop("key", lambda: "k"), sleep=self.slept.append,
                                 clock=kw.pop("clock", lambda: 0), **kw)

    A = {"day": "2026-12-28", "title": "A", "summary": ""}

    def test_the_judge_and_the_topics_work_through_it(self):
        c = self.client(said('{"label":"same"}'))
        v = judge.ask(self.A, self.A, post=c.chat)
        self.assertEqual((v.label, v.down, len(self.sent)), ("same", False, 2))
        self.assertEqual([b["model"] for _, b, _ in self.sent], [openrouter.CHAT_MODEL] * 2)
        self.assertEqual([b.get("reasoning") for _, b, _ in self.sent], [None, {"enabled": False}])
        self.assertNotIn("chat_template_kwargs", self.sent[1][1])
        self.assertAlmostEqual(c.usd, 0.002)
        c = self.client(said('{"topics":["health"]}'))
        self.assertEqual(topics.ask({"domain": "a", "title": "T", "summary": ""}, post=c.chat).label, "health")

    def test_the_live_feed_has_its_own_model(self):
        c = self.client(said("{}"))
        self.assertEqual(c.write({"messages": [], "reasoning": {"effort": "low"}})["choices"][0]["message"]["content"], "{}")
        self.assertEqual((self.sent[0][1]["model"], self.sent[0][1]["reasoning"]), (openrouter.WRITE_MODEL, {"effort": "low"}))
        self.assertAlmostEqual(c.usd, 0.001)

    def test_a_busy_service_is_asked_again_after_a_wait(self):
        c = self.client(http(429), OSError("reset"), {"error": {"code": 502}}, said("x"))
        self.assertEqual(c.chat({})["model"], "real")
        self.assertEqual((self.slept, c.ready()), (list(openrouter.WAITS), (True, None)))

    def test_a_service_that_stays_away_is_down(self):
        c = self.client(http(503))
        v = judge.ask(self.A, self.A, post=c.chat)
        self.assertEqual((v.label, v.down, len(self.sent), c.ready()[0]), (None, True, 5, False))
        self.assertIn("HTTP 503", c.why)

    def test_a_good_answer_ends_the_trouble(self):
        c = self.client(*[http(503)] * 5, said("x"))
        self.assertRaises(openrouter.Down, c.chat, {})
        self.assertFalse(c.ready()[0])
        c.chat({})
        self.assertEqual(c.ready(), (True, None))

    def test_a_refused_account_is_down_at_once(self):
        for answer in (http(401), http(402), {"error": {"code": 402}}):
            c = self.client(answer)
            v = judge.ask(self.A, self.A, post=c.chat)
            self.assertEqual((v.down, len(self.sent), "refused the account" in c.why), (True, 1, True))
        c = self.client(http(403))
        self.assertTrue(judge.ask(self.A, self.A, post=c.chat).down)
        self.assertIn("refused the account", c.why)

    def only(self, bad, title="BAD"):
        """A service that fails for the item with that title and works for everything else."""
        def answer(body):
            if title in json.dumps(body.get("messages")):
                raise bad
            return said('{"label":"different"}')
        return self.client(answer)

    def test_a_request_that_alone_fails_costs_only_its_item(self):
        for bad in (http(403), http(400), http(503), TimeoutError("timed out")):
            c = self.only(bad)
            v = judge.ask(dict(self.A, title="BAD"), self.A, post=c.chat)
            self.assertEqual((v.label, v.down, c.ready()), (None, False, (True, None)))
            self.assertEqual(judge.ask(self.A, self.A, post=c.chat).label, "different")

    def test_a_slow_failure_is_not_tried_for_ever(self):
        times = iter(range(0, 9999, 90))
        c = self.client(TimeoutError("timed out"), clock=lambda: next(times))
        self.assertRaises(openrouter.Down, c.chat, {})
        self.assertEqual(len(self.sent), 3)

    def test_the_probe_asks_both_models(self):
        c = self.client(lambda b: vectors(b) if "input" in b else said("OK"))
        self.assertEqual((c.probe(), [p for p, _, _ in self.sent]), ((True, None), ["embeddings", "chat/completions"]))

        def no_chat(body):
            if "input" in body:
                return vectors(body)
            raise http(503)
        self.assertFalse(self.client(no_chat).probe()[0])
        self.assertFalse(self.client(http(400)).probe()[0], "embeddings it rejects are no use either")

    def test_a_service_that_rejects_everything_is_down(self):
        c = self.client(http(400))
        v = judge.ask(self.A, self.A, post=c.chat)
        self.assertEqual((v.down, len(self.sent)), (True, 2), "even the plain question is rejected")

    def test_nothing_is_sent_past_the_budget(self):
        c = self.client(said("x", cost=0.5), month_usd=openrouter.MONTH_CAP - 0.4)
        c.chat({})
        self.assertRaisesRegex(openrouter.Down, "budget", c.chat, {})
        self.assertEqual(len(self.sent), 1)

    def test_vectors_come_back_unit_length_and_in_order(self):
        def answer(body):
            return {"data": [{"index": i, "embedding": [3.0 * (i == j) for j in range(DIM)]}
                             for i in range(len(body["input"]))][::-1], "usage": {}}
        c = self.client(answer)
        rows = [("i:%d" % n, "text %d" % n) for n in range(openrouter.BATCH + 2)]
        got = c.embed(rows)
        self.assertEqual((set(got), len(self.sent)), ({r for r, _ in rows}, 2))
        v = lane._unpack(got["i:1"])
        self.assertEqual((len(v), v[1], math.sumprod(v, v)), (DIM, 1.0, 1.0))
        self.assertEqual(self.sent[1][1]["input"][1], lane.embedder.INSTRUCTION + "text 65")

    def test_incomplete_or_unusable_vectors_are_a_failure(self):
        def one_short(body):
            return dict(vectors(body), data=vectors(body)["data"][1:])
        for bad in (one_short, lambda b: vectors(b, first=0.0), lambda b: vectors(b, first=float("nan")),
                    lambda b: {"data": [{"index": 0, "embedding": [1.0]}]},
                    lambda b: {"data": [dict(vectors(b)["data"][0], index=7)]}):
            c = self.client(bad)
            self.assertRaises(openrouter.Down, c.embed, [("i:1", "t")])
            self.assertFalse(c.ready()[0])

    def test_the_key_is_read_from_the_file_and_never_shown(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "auth.json")
            self.assertRaisesRegex(openrouter.Down, "no OpenRouter key", openrouter.read_key, path)
            with open(path, "w") as fh:
                json.dump({"openrouter": {"key": "sk-secret"}}, fh)
            self.assertEqual(openrouter.read_key(path), "sk-secret")
            c = self.client(http(401), key=lambda: openrouter.read_key(path))
            self.assertNotIn("sk-secret", judge.ask(self.A, self.A, post=c.chat).note + c.why)
        c = self.client(said("x"), key=lambda: openrouter.read_key(path))
        self.assertEqual((c.probe()[0], self.sent), (False, []))


class RunTickTest(unittest.TestCase):
    def setUp(self):
        self.conn = state.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.used, self.fail = [], None
        for p in (mock.patch.object(lane, "log", lambda m: None), mock.patch.object(lane, "tick", self.fake_tick)):
            p.start()
            self.addCleanup(p.stop)

    def fake_tick(self, conn, repo, feeds, now, models=True, failures=None, vectors=None, polling=True, **use):
        self.polled = polling
        self.used.append((models, vectors, sorted(use)))
        if self.fail:
            failures.append(self.fail)
        return {}

    def run_tick(self, up=True, hour=14, client=True, now=NOW):
        c = openrouter.Client(send=lambda p, b, k: (vectors(b) if "input" in b else said("OK")) if up else (_ for _ in ()).throw(http(503)),
                              key=lambda: "k", sleep=lambda s: None) if client else None
        a = argparse.Namespace(repo="r", model_hours="1-6")
        with mock.patch.object(lane.time, "localtime", lambda: argparse.Namespace(tm_hour=hour)):
            return lane.run_tick(self.conn, a, {"a": {}}, now, c)

    def trouble(self):
        return {r["kind"]: (r["since"], r["detail"]) for r in self.conn.execute("SELECT * FROM trouble")}

    def test_hosted_models_day_and_night(self):
        for hour in (3, 14):
            self.assertEqual(self.run_tick(hour=hour), "openrouter")
        self.assertEqual(self.used[0], (True, (openrouter.VECTOR_MODEL, openrouter.COMPARE_MIN),
                                        ["ask", "ask_topics", "embed", "ready"]))
        self.assertEqual(self.trouble(), {})
        self.assertAlmostEqual(lane_health.month_usd(self.conn, NOW), 0.0022)

    def test_without_them_the_mac_works_at_night_and_waits_by_day(self):
        self.assertEqual((self.run_tick(up=False), self.run_tick(up=False, hour=3, now=NOW + dt.timedelta(hours=12))),
                         ("none", "mac"))
        self.assertEqual(self.used, [(False, None, []), (True, None, [])])
        self.assertEqual(self.trouble()["models"][0], state.iso(NOW), "the date it began")
        self.run_tick()
        self.assertEqual(self.trouble(), {})

    def test_a_failure_in_the_middle_is_recorded(self):
        self.fail = "HTTP 503"
        self.run_tick()
        self.assertEqual((self.trouble()["models"][1], len(self.used)), ("HTTP 503", 1))

    def test_at_night_the_mac_goes_on_after_a_failure_in_the_middle(self):
        self.fail = "HTTP 503"
        self.fake_failures = None
        with mock.patch.object(lane, "tick", lambda *a, failures=None, **k: self.fake_tick(*a, failures=[] if failures is None else failures, **k)):
            self.assertEqual(self.run_tick(hour=3), "mac")
        self.assertEqual((len(self.used), self.used[1], self.polled), (2, (True, None, []), False))
        self.assertEqual(self.trouble()["models"][1], "HTTP 503")

    def test_the_mac_alone(self):
        self.assertEqual([self.run_tick(client=False, hour=h) for h in (3, 14)], ["mac", "none"])

    def test_the_cost_is_kept_when_the_tick_dies(self):
        with mock.patch.object(lane, "tick", side_effect=ValueError):
            self.assertRaises(ValueError, self.run_tick)
        self.assertGreater(lane_health.month_usd(self.conn, NOW), 0)
        self.assertEqual(lane_health.month_usd(self.conn, NOW + dt.timedelta(days=5)), 0)
        self.assertEqual(lane_health.month_usd(self.conn, NOW - dt.timedelta(days=31)), 0)

    def test_the_status_file_names_what_is_wrong(self):
        self.conn.execute("INSERT INTO feeds (name, last_status, fails) VALUES ('a', '403', 2), ('gone', '403', 9)")
        self.run_tick()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "status.json")
            lane_health.write(self.conn, path, NOW, "openrouter", 5.0)
            got = alerts.load(path)
        self.assertEqual([(t["kind"], t["detail"]) for t in got["trouble"]], [("feed:a", "HTTP 403")])
        self.assertEqual((got["at"], got["engine"], got["month_cap"]), (state.iso(NOW), "openrouter", 5.0))
        self.conn.execute("UPDATE feeds SET fails = 0")
        self.run_tick()
        self.assertEqual(self.trouble(), {})


class StoredTest(unittest.TestCase):
    """The real tick with faults between its stages, and vectors of two engines side by side."""

    def setUp(self):
        self.conn = state.connect(":memory:")
        self.addCleanup(self.conn.close)
        p = mock.patch.object(lane, "log", lambda m: None)
        p.start()
        self.addCleanup(p.stop)

    def test_an_interrupted_poll_is_read_again(self):
        feeds = {"a": {"url": "https://a.org/rss", "domain": "a.org"}}
        got = {"status": "200", "etag": "new", "last_modified": None, "error": None, "entries": []}
        a = argparse.Namespace(repo="r", model_hours="1-6")
        client = openrouter.Client(send=lambda p, b, k: vectors(b) if "input" in b else said("OK"), key=lambda: "k")
        real = lane.poll
        with mock.patch.object(lane, "poll", lambda c, f, n, fetch: real(c, f, n, fetch=lambda u, p: got)), \
                mock.patch.object(lane, "ingest", side_effect=KeyboardInterrupt):
            self.assertRaises(KeyboardInterrupt, lane.run_tick, self.conn, a, feeds, NOW, client)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM feeds").fetchone()[0], 0)
        self.assertGreater(lane_health.month_usd(self.conn, NOW), 0)

    def test_going_on_does_not_read_the_feeds_again(self):
        read = []
        with tempfile.TemporaryDirectory() as repo:
            os.makedirs(os.path.join(repo, "index", "stories"))
            for polling in (False, True):
                lane.tick(self.conn, repo, {"a": {"url": "https://a.org/rss", "domain": "a.org"}}, NOW, polling=polling,
                          fetch=lambda u, p: read.append(u) or {"status": "304", "etag": None, "last_modified": None,
                                                                "entries": None, "error": None})
                self.assertEqual(len(read), int(polling))

    def records(self, n):
        return [{"ref": "s:%d" % i, "title": "T%d" % i, "summary": "", "at": NOW} for i in range(n)]

    def test_each_engine_keeps_its_vectors(self):
        asked = []

        def engine(first):
            def embed(rows):
                asked.append(len(rows))
                return {r: struct.pack("<2e", first, 0.0) for r, _ in rows}
            return embed
        for name, first in (("hosted", 1.0), ("mac", 0.5), ("hosted", 9.0), ("mac", 9.0)):
            recs = self.records(3)
            lane.attach_vectors(self.conn, recs, engine(first), name)
            self.assertEqual({r["vec"][0] for r in recs}, {1.0 if name == "hosted" else 0.5})
        self.assertEqual(asked, [3, 3])

    def test_a_failure_keeps_the_vectors_already_computed(self):
        asked = []

        def embed(rows):
            asked.append(len(rows))
            if len(asked) == 2:
                raise openrouter.Down("gone")
            return {r: struct.pack("<2e", 1.0, 0.0) for r, _ in rows}
        n = lane.EMBED_CHUNK + 5
        self.assertRaises(openrouter.Down, lane.attach_vectors, self.conn, self.records(n), embed, "m")
        lane.attach_vectors(self.conn, self.records(n), embed, "m")
        self.assertEqual(asked, [lane.EMBED_CHUNK, 5, 5])

    def test_embedding_stops_when_the_time_is_up(self):
        times = iter((0, 1, lane.MODEL_BUDGET + 1))
        with mock.patch.object(lane.time, "monotonic", lambda: next(times)):
            self.assertRaisesRegex(RuntimeError, "out of time", lane.attach_vectors, self.conn,
                                   self.records(lane.EMBED_CHUNK + 5), lambda rows: {r: b"" for r, _ in rows}, "m")

    def test_an_older_state_file_keeps_its_vectors(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "lane.db")
            old = sqlite3.connect(path)
            old.execute("CREATE TABLE vectors (ref TEXT PRIMARY KEY, model TEXT NOT NULL, text_hash TEXT NOT NULL,"
                        " day TEXT NOT NULL, vec BLOB NOT NULL)")
            old.execute("INSERT INTO vectors VALUES ('i:1', 'mac', 'h', '2026-12-28', x'00')")
            old.commit()
            old.close()
            for _ in range(2):
                conn = state.connect(path)
                conn.execute("INSERT OR REPLACE INTO vectors VALUES ('i:1', 'hosted', 'h', '2026-12-28', x'01')")
                conn.commit()
                got = [tuple(r) for r in conn.execute("SELECT model, vec FROM vectors ORDER BY model")]
                conn.close()
                self.assertEqual(got, [("hosted", b"\x01"), ("mac", b"\x00")])


class AlertTest(unittest.TestCase):
    def found(self, **status):
        return alerts.problems(dict({"at": state.iso(NOW)}, **status), NOW)

    def since(self, kind, detail="HTTP 503", **ago):
        return self.found(trouble=[{"kind": kind, "since": state.iso(NOW - dt.timedelta(**ago)), "detail": detail}])

    def test_how_long_is_too_long(self):
        self.assertEqual([bool(self.since("models", minutes=m)) for m in (119, 120)], [False, True])
        self.assertEqual([bool(self.since("feed:x", hours=h)) for h in (71, 72)], [False, True])
        self.assertEqual([bool(alerts.problems({"at": state.iso(NOW - dt.timedelta(minutes=m))}, NOW)) for m in (179, 181)],
                         [False, True])
        self.assertEqual(alerts.problems({}, NOW), {"stopped": "never"})

    def test_only_what_was_seen_to_last_counts(self):
        """One failed tick, then the lid closed for two hours."""
        at = NOW - dt.timedelta(hours=2, minutes=3)
        trouble = [{"kind": "models", "since": state.iso(at), "detail": "HTTP 503"}]
        self.assertEqual(alerts.problems({"at": state.iso(at), "trouble": trouble}, NOW), {})

    def run_check(self, folder, now, **status):
        with open(os.path.join(folder, "status"), "w") as fh:
            json.dump(status, fh)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            alerts.main(["--status", os.path.join(folder, "status"), "--state", os.path.join(folder, "state"),
                         "--now", now.isoformat()])
        return out.getvalue()

    def test_a_long_tick_after_sleep_is_no_alarm_and_ends_no_other(self):
        old, minute = state.iso(NOW - dt.timedelta(hours=9)), dt.timedelta(minutes=1)
        with tempfile.TemporaryDirectory() as tmp:
            alerts.save(os.path.join(tmp, "state"), {"sent": ["models"]})
            for m in (5, 15, 59):
                self.assertEqual(self.run_check(tmp, NOW + m * minute, at=old, started=state.iso(NOW)), "")
            self.assertEqual(self.run_check(tmp, NOW + 70 * minute, at=old, started=state.iso(NOW)), "")
            self.assertIn("stopped", self.run_check(tmp, NOW + 80 * minute, at=old, started=state.iso(NOW)))

    def test_two_sightings_hours_apart_are_not_in_a_row(self):
        old = state.iso(NOW - dt.timedelta(hours=9))
        with tempfile.TemporaryDirectory() as tmp:
            for h in (0, 5, 10):
                self.assertEqual(self.run_check(tmp, NOW + dt.timedelta(hours=h), at=old), "")

    def test_the_start_of_a_tick_keeps_the_rest_of_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "status.json")
            lane_health.started(path, NOW)
            self.assertEqual(alerts.load(path), {"started": state.iso(NOW)})
            alerts.save(path, {"at": "x", "trouble": [1]})
            lane_health.started(path, NOW)
            self.assertEqual(alerts.load(path), {"at": "x", "trouble": [1], "started": state.iso(NOW)})

    def test_a_dropped_connection_is_not_a_refused_account(self):
        self.assertEqual(self.since("models", "OpenRouter is not answering: URLError: Connection refused", minutes=1), {})

    def test_what_does_not_mend_itself_is_told_at_once(self):
        for why in ("the month's budget of $15 is spent", "OpenRouter refused the account: HTTP 402", "no OpenRouter key: KeyError"):
            self.assertIn("models", self.since("models", why, minutes=1))

    def test_the_budget_warning(self):
        self.assertEqual([list(self.found(month_usd=u, month_cap=5.0)) for u in (3.9, 4.0)], [[], ["spend:2026-12"]])

    def test_a_live_feed_that_stands_still_is_told_once_and_not_twice_for_one_cause(self):
        def trouble(hours, *kinds):
            return self.found(trouble=[{"kind": k, "since": state.iso(NOW - dt.timedelta(hours=hours)), "detail": "x"} for k in kinds])
        self.assertEqual([trouble(2, "live"), trouble(3, "live"), trouble(3, "live", "models")],
                         [{"live": None}, {"live": "x"}, {"live": None, "models": "x"}])
        self.assertEqual([k for k, _, _ in alerts.messages({"live": "x"}, [], False)], [["live"]])
        self.assertEqual(alerts.messages({"live": "x"}, ["live"], False), [])
        self.assertIn("the live feed", alerts.messages({}, ["live"], False)[0][2])
        self.assertEqual([k for k, _, _ in alerts.messages(trouble(3, "live", "models"), ["live"], False)], [["models"]], "not over")
        self.assertEqual(alerts.messages(trouble(2, "live"), [], False), [])

    def test_silent_feeds_share_one_message(self):
        got = alerts.messages({"feed:b": "HTTP 403", "feed:a": "no answer"}, [], False)
        self.assertEqual([(k, t) for k, t, _ in got], [(["feed:a", "feed:b"], "News feeds: 2 sources silent for 3 days")])
        self.assertEqual(alerts.messages({"feed:a": "x"}, ["feed:a"], False), [])

    def test_a_stopped_job_ends_nothing_else(self):
        self.assertEqual(alerts.messages({"stopped": "never"}, ["models"], False), [])
        self.assertEqual([k for k, _, _ in alerts.messages({}, ["models", "spend:2026-11"], False)], [["-models"]])


if __name__ == "__main__":
    unittest.main()
