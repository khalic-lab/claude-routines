"""Stage 3 of the lane: ask the local model one narrow question about one pair of items.

    same         B reports the occurrence A already reported
    development  B is a further step in the story of A
    different    merely similar

The endpoint is mlxctl's `resident` alias on this Mac, so the model behind it can change without a
code change here. Requests go one at a time: parallel requests switch off the model's fast decoding
path (about 5 tokens/s against about 100, measured 2026-12-28).

A `same` needs two votes: the reasoned answer and a quick one without reasoning. It is the only
answer that can lose a story, and the mistakes the two make differ: every follow-up that reasoning
wrongly called `same` in the benchmark, the quick answer called `development`. When they disagree
the pair is a `development`, which keeps the item.

Call ready() first. A request to a stopped model could make the daemon load it, and the owner stops
the resident on purpose to run something else in its place.

ask() never raises. It returns a Verdict whose label is None when the model could not settle the
pair, and `down` says whether it answered at all, so the caller can stop asking for this tick.
"""
import collections
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request

BASE = os.environ.get("LANE_MODEL_BASE", "http://127.0.0.1:7777")
URL = BASE + "/proxy/resident/v1/chat/completions"
STATE_URL = BASE + "/v1/models/resident"
MODEL = "resident"
LABELS = ("same", "development", "different")
SUMMARY_CHARS = 350
MAX_TOKENS = (2000, 4000)    # the model reasons first and that counts; the second is the retry
TIMEOUT = 120

# The wording the benchmark was run with (docs/PLAN-2026-12-28-local-first-phases.md, 4.3).
# Changing it means running bench.py again.
SYSTEM = (
    "You compare two news items. A is the earlier one, B the later or same-day one. Give exactly one label.\n"
    "\"same\": A and B report the same occurrence, announcement, result, paper or decision; different wording,"
    " outlet, detail or angle does not matter.\n"
    "\"development\": B reports a later or further step in the same specific story as A.\n"
    "\"different\": separate events, matches, papers, products, places or people that are merely on a similar"
    " topic or in the same series.\n"
    "Be strict about identity: two different papers, matches, earthquakes, strikes, elections or court cases are"
    " \"different\" even when the wording is nearly identical. A preview and its result is \"development\".\n"
    "Answer with JSON only: {\"label\":\"same\" or \"development\" or \"different\"}")

Verdict = collections.namedtuple("Verdict", "label secs model down note")


def pair_text(a, b):
    """Both items as the model reads them; each is a dict with day, title, summary."""
    return "\n".join("%s (%s): %s -- %s" % (name, x["day"], x["title"], (x["summary"] or "")[:SUMMARY_CHARS])
                     for name, x in (("A", a), ("B", b)))


def parse_label(text):
    """The label in an answer, or None. Takes the last JSON object that carries one."""
    for m in reversed(re.findall(r"\{[^{}]*\}", text or "")):
        try:
            label = json.loads(m).get("label")
        except ValueError:
            continue
        if label in LABELS:
            return label
    return None


def _open(req, timeout):
    # No proxy: this is a loopback address, whatever the shell exports.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            return json.load(resp)
    except http.client.HTTPException as exc:      # the model stopped in the middle of its answer
        raise ConnectionError("answer cut off: %s" % type(exc).__name__) from exc


def _post(body):
    return _open(urllib.request.Request(URL, data=json.dumps(body).encode(),
                                        headers={"Content-Type": "application/json"}), TIMEOUT)


def ready(get=lambda: _open(STATE_URL, 5)):
    """(True, None) when the resident model is loaded, else (False, why)."""
    try:
        m = get()
        if m.get("pid") and m.get("state") not in ("stopped", "stopping", "starting", "loading", "error"):
            return True, None
        return False, "%s is %s" % (m.get("id"), m.get("state"))
    except (OSError, ValueError, AttributeError) as exc:
        return False, str(exc)[:120]


def confirms(a, b, post=_post):
    """The quick answer to the same question: (label or None, note)."""
    body = {"model": MODEL, "temperature": 0, "max_tokens": 60,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": pair_text(a, b)}]}
    try:
        label = parse_label(post(body)["choices"][0]["message"].get("content"))
        return label, "the quick answer was %s" % label
    except (OSError, KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
        return None, "no quick answer: %s" % type(exc).__name__


def ask(a, b, post=_post):
    t0, note, model = time.time(), None, None
    for budget in MAX_TOKENS:
        body = {"model": MODEL, "temperature": 0, "max_tokens": budget,
                "messages": [{"role": "system", "content": SYSTEM},
                             {"role": "user", "content": pair_text(a, b)}]}
        try:
            got = post(body)
            choice = got["choices"][0]
            text, model = choice["message"].get("content"), got.get("model")
        except urllib.error.HTTPError as exc:
            return Verdict(None, time.time() - t0, model, exc.code >= 500, "HTTP %d" % exc.code)
        except OSError as exc:               # refused, reset, timed out
            return Verdict(None, time.time() - t0, model, True, str(exc)[:120])
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
            note = "unreadable answer: %s" % type(exc).__name__
            continue
        label = parse_label(text)
        if label == "same":
            second, note = confirms(a, b, post)
            if second != "same":
                return Verdict("development", time.time() - t0, model, False, "unconfirmed same, " + note)
            return Verdict("same", time.time() - t0, model, False, None)
        if label:
            return Verdict(label, time.time() - t0, model, False, None)
        note = "no label, finish_reason=%s" % choice.get("finish_reason")
    return Verdict(None, time.time() - t0, model, False, note)
