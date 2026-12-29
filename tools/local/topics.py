"""Topics for the items worth writing about (`new` and `development`): one or two of the site's beats.

Two steps. A feed that only ever covers one topic says so in sources/feeds.yml, and its items take
that. Every other item is one short question to the local model, without reasoning (about 0.5 s).
There is no embedding step. The best one tried, Qwen3-Embedding-4B told to classify by topic and trained on
labelled feed items, gets 82% of the main topics right on feeds with mixed topics; the model gets 89%
(docs/PLAN-2026-12-28-local-first-phases.md, 4.4).

ask() never raises. Its Verdict's label is the topics joined by a comma, the best one first, or
None when the model gave nothing usable.
"""
import json
import re
import time
import urllib.error

import judge

# The site's beats (a test compares them), and `sports`, which is no beat: by that label the live feed leaves sport out.
TOPICS = ("switzerland", "geopolitics", "politics", "economy", "ai-ml", "science", "health", "security",
          "tech", "sports", "world")
SUMMARY_CHARS = 500
QUICK_TOKENS, REASONED_TOKENS = 40, 2000

# The wording the benchmark was run with. Changing it means running `bench.py topics` again.
SYSTEM = """You sort news items into topics. Topics: switzerland, geopolitics, politics, economy, ai-ml, science, health, security, tech, sports, world.
- switzerland: mainly about Switzerland
- geopolitics: relations and conflict between states, wars included
- politics: one country's domestic politics, elections, courts
- economy: business, markets, trade, central banks
- ai-ml: AI models, AI research, AI companies
- science: research other than medicine and AI
- health: medicine and public health, studies included
- security: cyber attacks, espionage, crime against systems; not war
- tech: other technology
- sports
- world: disasters, accidents, society, and only what fits none of the others
Pick the most specific that fits. Give the best topic first, and a second only when the item is genuinely about both.
Answer with JSON only: {"topics":["..."]}"""


def item_text(item):
    return "(%s) %s\n%s" % (item["domain"], item["title"], (item["summary"] or "")[:SUMMARY_CHARS])


def parse(text):
    """The topics in an answer, two at most, or []. Takes the last JSON object that carries any."""
    for m in reversed(re.findall(r"\{[^{}]*\}", text or "")):
        try:
            said = json.loads(m).get("topics")
        except ValueError:
            continue
        good = [t for t in said if t in TOPICS] if isinstance(said, list) else []
        if good:
            return list(dict.fromkeys(good))[:2]
    return []


def ask(item, post=judge._post):
    """One quick question; when its answer holds no topic (about 3 in 100), once more with reasoning."""
    t0, note, model = time.time(), None, None
    for quick in (True, False):
        body = {"model": judge.MODEL, "temperature": 0, "max_tokens": QUICK_TOKENS if quick else REASONED_TOKENS,
                "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": item_text(item)}]}
        if quick:
            body["chat_template_kwargs"] = {"enable_thinking": False}
        try:
            got = post(body)
            text, model = got["choices"][0]["message"].get("content"), got.get("model")
        except urllib.error.HTTPError as exc:
            return judge.Verdict(None, time.time() - t0, model, exc.code >= 500, "HTTP %d" % exc.code)
        except OSError as exc:               # refused, reset, timed out
            return judge.Verdict(None, time.time() - t0, model, True, str(exc)[:120])
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
            note = "unreadable answer: %s" % type(exc).__name__
            continue
        found = parse(text)
        if found:
            return judge.Verdict(",".join(found), time.time() - t0, model, False, None)
        note = "no topic in the answer"
    return judge.Verdict(None, time.time() - t0, model, False, note)
