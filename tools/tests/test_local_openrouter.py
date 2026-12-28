"""The hosted models (tools/local/openrouter.py), the lane's choice between them and the Mac's
(lane.run_tick), and what it writes and alerts about its own health. Nothing here uses the network."""
import argparse
import datetime as dt
import importlib.util
import io
import json
import math
import os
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
        return openrouter.Client(send=send, key=kw.pop("key", lambda: "k"), sleep=self.slept.append, **kw)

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

    def test_a_busy_service_is_asked_again_after_a_wait(self):
        c = self.client(http(429), OSError("reset"), {"error": {"code": 502}}, said("x"))
        self.assertEqual(c.chat({})["model"], "real")
        self.assertEqual((self.slept, c.ready()), (list(openrouter.WAITS), (True, None)))

    def test_a_service_that_stays_away_is_down(self):
        c = self.client(http(503))
        v = judge.ask(self.A, self.A, post=c.chat)
        self.assertEqual((v.label, v.down, len(self.sent), c.ready()[0]), (None, True, 4, False))
        self.assertIn("HTTP 503", c.why)

    def test_a_refused_account_is_down_at_once(self):
        for code in (401, 402, 403):
            c = self.client(http(code))
            v = judge.ask(self.A, self.A, post=c.chat)
            self.assertEqual((v.down, len(self.sent), "refused" in c.why), (True, 1, True))

    def test_a_request_it_rejects_is_about_that_item(self):
        c = self.client(http(400))
        v = judge.ask(self.A, self.A, post=c.chat)
        self.assertEqual((v.down, len(self.sent), c.ready()[0]), (False, 1, True))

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
                    lambda b: {"data": [{"index": 0, "embedding": [1.0]}]}):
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

    def fake_tick(self, conn, repo, feeds, now, models=True, failures=None, vectors=None, **use):
        self.used.append((models, vectors, sorted(use)))
        if self.fail:
            failures.append(self.fail)
        return {}

    def run_tick(self, up=True, hour=14, client=True, now=NOW):
        c = openrouter.Client(send=lambda p, b, k: vectors(b) if up else (_ for _ in ()).throw(http(503)),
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
        self.assertAlmostEqual(lane_health.month_usd(self.conn, NOW), 0.0002)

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
        self.assertEqual(self.trouble()["models"][1], "HTTP 503")

    def test_the_mac_alone(self):
        self.assertEqual([self.run_tick(client=False, hour=h) for h in (3, 14)], ["mac", "none"])

    def test_the_cost_is_kept_when_the_tick_dies(self):
        with mock.patch.object(lane, "tick", side_effect=ValueError):
            self.assertRaises(ValueError, self.run_tick)
        self.assertGreater(lane_health.month_usd(self.conn, NOW), 0)
        self.assertEqual(lane_health.month_usd(self.conn, NOW + dt.timedelta(days=5)), 0)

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

    def test_what_does_not_mend_itself_is_told_at_once(self):
        for why in ("the month's budget of $5 is spent", "OpenRouter refused the account: HTTP 402", "no OpenRouter key: KeyError"):
            self.assertIn("models", self.since("models", why, minutes=1))

    def test_the_budget_warning(self):
        self.assertEqual([list(self.found(month_usd=u, month_cap=5.0)) for u in (3.9, 4.0)], [[], ["spend:2026-12"]])

    def test_silent_feeds_share_one_message(self):
        got = alerts.messages({"feed:b": "HTTP 403", "feed:a": "no answer"}, [], False)
        self.assertEqual([(k, t) for k, t, _ in got], [(["feed:a", "feed:b"], "News feeds: 2 sources silent for 3 days")])
        self.assertEqual(alerts.messages({"feed:a": "x"}, ["feed:a"], False), [])

    def test_a_stopped_job_ends_nothing_else(self):
        self.assertEqual(alerts.messages({"stopped": "never"}, ["models"], False), [])
        self.assertEqual([k for k, _, _ in alerts.messages({}, ["models", "spend:2026-11"], False)], [["-models"]])


if __name__ == "__main__":
    unittest.main()
