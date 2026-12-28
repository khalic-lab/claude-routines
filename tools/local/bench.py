#!/usr/bin/env python3
"""Measure the lane's stages on 548 labelled pairs and 300 labelled items, all real.

    bench.py embed                      how many duplicates and developments pass the cut-off
    bench.py judge [--per-label N]      the model's answers against the labels, one pair at a time
    bench.py topics                     the topics of 300 feed items against two raters'
    ... --openrouter                    the same with the hosted models (a full run costs a few cents)

The pairs (tools/tests/fixtures/local_pairs.jsonl) come from 515 feed items and 797 published stories of
November and December 2026. The first 290 are the closest ones by eleven embedding models, so they say
nothing about duplicates that no embedding finds. The rest ("by": "reading") were found by readers who
went through two weeks of items without any scores, plus 45 close pairs they had not linked. Two raters labelled them blind; `label` is null where they disagreed, and those pairs are skipped.
The 300 items (local_topics.jsonl) are what the lane first saw on 2026-12-28, labelled blind by two raters.
Run it after changing the embedding model, the cut-off, the prompt or the resident model.
"""
import argparse
import collections
import json
import math
import os
import random
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import judge  # noqa: E402
import lane  # noqa: E402
import mech  # noqa: E402
import openrouter  # noqa: E402
import topics  # noqa: E402

ITEMS = os.path.join(_HERE, "..", "tests", "fixtures", "local_topics.jsonl")
CLIENT = None            # the hosted models, with --openrouter
PAIRS = os.path.join(_HERE, "..", "tests", "fixtures", "local_pairs.jsonl")


HOW = {}


def load_pairs():
    with open(PAIRS, encoding="utf-8") as fh:
        return [p for p in map(json.loads, fh) if p["label"]]


def distinct(p):
    a, b = (mech.doc_ids(x["title"], x["summary"], x["url"]) for x in (p["a"], p["b"]))
    return mech.distinct_documents(a, b)


def bench_embed(pairs):
    texts = {}
    for p in pairs:
        for side in "ab":
            texts["%d%s" % (p["id"], side)] = lane.dedup.embed_text(p[side]["title"], p[side]["summary"])
    vecs = {k: lane._unpack(v) for k, v in (CLIENT.embed if CLIENT else lane.run_embedder)(sorted(texts.items())).items()}
    cut = openrouter.COMPARE_MIN if CLIENT else lane.COMPARE_MIN
    kept, total = collections.Counter(), collections.Counter()
    for p in pairs:
        k = (p.get("by", "embeddings"), p["label"])
        total[k] += 1
        kept[k] += math.sumprod(vecs["%da" % p["id"]], vecs["%db" % p["id"]]) >= cut
    for by, label in sorted(total):
        print("found by %-10s %-12s at or above %.2f: %d of %d"
              % (by, label, cut, kept[by, label], total[by, label]))
    return 0


def bench_judge(pairs, per_label, seed):
    up, why = CLIENT.probe() if CLIENT else judge.ready()
    if not up:
        print("model not loaded: %s" % why)
        return 1
    if per_label:
        rng = random.Random(seed)
        pairs = [p for l in judge.LABELS for p in rng.sample([q for q in pairs if q["label"] == l], per_label)]
        rng.shuffle(pairs)
    got, secs, model = {}, [], None
    for n, p in enumerate(pairs, 1):
        v = judge.ask(p["a"], p["b"], **HOW)
        got[p["id"]], model = v.label, v.model or model
        secs.append(v.secs)
        print("%d/%d pair %d: want %s, got %s, %.1f s %s"
              % (n, len(pairs), p["id"], p["label"], v.label, v.secs, v.note or ""), flush=True)
    want = {p["id"]: p["label"] for p in pairs}
    apart = {p["id"] for p in pairs if distinct(p)}
    for name, says in (("model alone", {i for i, l in got.items() if l == "same"}),
                       ("with the different-document guard", {i for i, l in got.items() if l == "same"} - apart)):
        right = sum(want[i] == "same" for i in says)
        print("%s: %d of %d `same` answers right, finds %d of %d duplicates"
              % (name, right, len(says), right, sum(l == "same" for l in want.values())))
    print("three-way agreement %d of %d, unanswered %d" % (
        sum(got[i] == want[i] for i in want), len(want), sum(l is None for l in got.values())))
    wrong = collections.Counter((want[i], got[i]) for i in want if got[i] != want[i])
    print("errors: " + ", ".join("%s called %s: %d" % (a, b, n) for (a, b), n in wrong.most_common()))
    secs.sort()
    print("%s: mean %.1f s, median %.1f s, 95th percentile %.1f s, %d s in all"
          % (model, sum(secs) / len(secs), secs[len(secs) // 2], secs[int(len(secs) * .95)], sum(secs)))
    return 0


def bench_topics():
    up, why = CLIENT.probe() if CLIENT else judge.ready()
    if not up:
        print("model not loaded: %s" % why)
        return 1
    with open(ITEMS, encoding="utf-8") as fh:
        items = [json.loads(line) for line in fh]
    first = either = asked = none = 0
    secs = []
    for n, item in enumerate(items, 1):
        a, b = item["raters"]
        if a[0] != b[0]:
            continue
        v = topics.ask(item, **HOW)
        asked += 1
        secs.append(v.secs)
        got = (v.label or "").split(",")
        none += not v.label
        first += got[0] == a[0]
        either += got[0] in a + b
        if got[0] != a[0] or n % 25 == 0:
            print("%d/%d %s: want %s, got %s, %.1f s" % (n, len(items), item["title"][:60], a, got, v.secs), flush=True)
    print("main topic right %d of %d, one a rater gave %d, no answer %d; mean %.2f s, longest %.1f s"
          % (first, asked, either, none, sum(secs) / len(secs), max(secs)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=("embed", "judge", "topics"))
    ap.add_argument("--per-label", type=int, default=0, help="N pairs of each label (0 = all)")
    ap.add_argument("--seed", type=int, default=int(time.time()) % 1000)
    ap.add_argument("--openrouter", action="store_true", help="measure the hosted models")
    a = ap.parse_args()
    if a.openrouter:
        global CLIENT
        CLIENT = openrouter.Client()
        HOW["post"] = CLIENT.chat
    if a.what == "topics":
        return bench_topics()
    pairs = load_pairs()
    return bench_embed(pairs) if a.what == "embed" else bench_judge(pairs, a.per_label, a.seed)


if __name__ == "__main__":
    sys.exit(main())
