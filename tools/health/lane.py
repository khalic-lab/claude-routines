#!/usr/bin/env python3
"""Problems of the feed job worth a notification, once each, and once more when they are over.

Run by the bridge every daytime tick, next to freshness.py and with the same contract: one line per
message, `<keys>\\t<title>\\t<body>`, and `--mark KEYS` only after ntfy has taken it, so a lost push is sent
again. The keys of a "works again" message start with "-".

    stopped   no finished tick for 3 hours and none begun in the last one, seen on two runs in a row (after
              sleep the job needs a moment)
    models    the hosted models unusable for 2 hours; at once when the budget is spent or the account refused
    live      the live feed not written for 3 hours, unless the models are the reason
    feed:X    a feed without a good read for 3 days
    spend     80% of the month's budget used, once a month

usage: lane.py --status FILE --state FILE [--now ISO] [--mark KEYS]
"""
import argparse
import datetime as dt
import json
import os
import sys

STOPPED = dt.timedelta(hours=3)
MODELS = dt.timedelta(hours=2)
LIVE = dt.timedelta(hours=3)
FEED = dt.timedelta(days=3)
SPEND = 0.8
WORKING = dt.timedelta(hours=1)
AGAIN = dt.timedelta(minutes=30)     # two sightings further apart than this are not in a row


def when(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    os.replace(path + ".tmp", path)


def problems(status, now):
    """{key: detail}, or None when nothing can be said: a tick is at work on an old file."""
    out = {}
    if not status.get("at") or now - when(status["at"]) > STOPPED:
        if status.get("started") and now - when(status["started"]) <= WORKING:
            return None
        return {"stopped": status.get("at") or "never"}     # the rest of an old file says nothing about now
    for t in status.get("trouble", []):
        age = when(status["at"]) - when(t["since"])         # as long as it was seen to last
        if t["kind"] == "models" and (age >= MODELS or "budget" in t["detail"] or "refused the account" in t["detail"]
                                      or "no OpenRouter key" in t["detail"]):
            out["models"] = t["detail"]
        elif t["kind"] == "live":                           # None: not over, and nothing to tell yet
            out["live"] = t["detail"] if age >= LIVE else None
        elif t["kind"].startswith("feed:") and age >= FEED:
            out[t["kind"]] = t["detail"]
    if any(t["kind"] == "models" for t in status.get("trouble", [])):
        out.update({"live": None} if "live" in out else {})     # one cause, one message
    if status.get("month_cap") and status.get("month_usd", 0) >= SPEND * status["month_cap"]:
        out["spend:" + status["at"][:7]] = "$%.2f of $%.0f" % (status["month_usd"], status["month_cap"])
    return out


def messages(found, sent, seen_before):
    """[(keys, title, body)]"""
    out = []
    if "stopped" in found and "stopped" not in sent and seen_before:
        out.append((["stopped"], "News feeds: the hourly job has stopped",
                    "No finished run since %s. New stories are not being collected. Log:"
                    " ~/Library/Logs/claude-routines-lane.log" % found["stopped"]))
    if "models" in found and "models" not in sent:
        out.append((["models"], "News feeds: the hosted models are not available",
                    "%s. New stories wait; the Mac sorts them between 01:00 and 06:00." % found["models"]))
    if found.get("live") and "live" not in sent:
        out.append((["live"], "Live feed: nothing written for 3 hours",
                    "%s. The page keeps what it has; the editions are not affected." % found["live"]))
    feeds = sorted(k for k in found if k.startswith("feed:") and k not in sent)
    if feeds:
        out.append((feeds, "News feeds: %d source%s silent for 3 days" % (len(feeds), "s" * (len(feeds) > 1)),
                    ", ".join("%s (%s)" % (k[5:], found[k]) for k in feeds)))
    for k in found:
        if k.startswith("spend:") and k not in sent:
            out.append(([k], "News feeds: most of this month's budget is used",
                        "%s. At the limit the hosted models stop and the Mac takes over at night." % found[k]))
    if "stopped" not in found:
        over = sorted(k for k in sent if k not in found and not k.startswith("spend:"))
        names = {"stopped": "the hourly job", "models": "the hosted models", "live": "the live feed"}
        if over:
            out.append((["-" + k for k in over], "News feeds: working again",
                        ", ".join(names.get(k, k[5:]) for k in over)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--status", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--now")
    ap.add_argument("--mark")
    a = ap.parse_args(argv)
    memory = load(a.state)
    sent = memory.get("sent", [])
    if a.mark:
        for k in a.mark.split(","):
            sent = [s for s in sent if s != k.lstrip("-")] + ([] if k.startswith("-") else [k])
        save(a.state, dict(memory, sent=sent))
        return 0
    now = when(a.now) if a.now else dt.datetime.now(dt.timezone.utc)
    found = problems(load(a.status), now)
    if found is None:
        return 0
    seen = memory.get("stopped_seen")
    for keys, title, body in messages(found, sent, bool(seen) and now - when(seen) <= AGAIN):
        print("%s\t%s\t%s" % (",".join(keys), title, " ".join(body.split())))
    save(a.state, dict(memory, sent=sent, stopped_seen=now.isoformat() if "stopped" in found else None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
