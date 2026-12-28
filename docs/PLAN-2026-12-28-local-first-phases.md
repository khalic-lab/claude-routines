# PLAN — Local first: an RSS lane with a three-stage cascade, for dedupe and Watch

**Date:** 2026-12-28 · **Status:** live for News since 2026-12-28 (§5); S1–S3 and S5 built; S4 open · **Branch:** `local-first-phase1`

**Owner's direction (Rafael, 2026-12-28):** move Watch and dedupe to the MacBook Pro, on Qwen 4 for now. No web
search: react to RSS only. "First mechanical dedupe, then embeddings, then and only then the model."
Local embeddings, chosen for the job. English only for now. Shadow first.

**What it serves:** one place for news instead of doomscrolling, Reddit included (`CLAUDE.md`, Purpose). The lane's part
is coverage: a story no feed carries, or one that a wrong `same` hides, breaks that promise.

Implementers build to §1–§3 and do not relitigate §0. Where a contract is silent, pick the simplest
stdlib answer and say so in the commit message.

---

## 0. Decisions

1. **One lane, two consumers.** A single job on the Mac polls feeds and settles whether each item is
   new. Dedupe is what the lane does. Watch is a consumer of its output.
2. **Three stages, strictly in order.** An item reaches a stage only if the previous one could not
   settle it: mechanical checks, then embeddings, then Qwen.
3. **Embeddings nominate, the model decides.** No embedding model tested can tell a duplicate from a
   follow-up (§4.2). Stage 2 therefore only answers "nothing like this before" or "compare with these
   three". There is no upper cosine threshold that declares a duplicate.
4. **The model answers one narrow question:** `same`, `development` or `different`, for one pair.
   Whether a development is worth publishing stays an editorial decision of the writer.
5. **Fail open.** Anything unsettled (model down, bad JSON, timeout) counts as new and is marked
   `unjudged`. The lane never drops an item silently.
6. **Embedding model: `Qwen3-Embedding-4B`, 4-bit** (English, German and French, 2,560 dimensions, Apache-2.0),
   chosen in §4.6. The first build was English only and used `gte-modernbert-base`.
7. **Model stage: the mlxctl `resident`** (`qwen4-35b-a3b-oq6e` today), reasoning on, one request at a
   time. Code uses the alias, so changing the model stays a one-line mlxctl change.
8. **Shadow first.** The lane writes nothing to the repository until it passes §5.
9. **The cloud side does not change.** `dedup.py`, its thresholds, the `embed-proxy` Worker and the
   stored `bge-m3` vectors stay as they are. The lane keeps its own vectors, so there is no migration
   and the cloud writers keep their check when the Mac is asleep.
10. **No resident service.** One `launchd` job that starts, works and exits. State is one SQLite file
    (stdlib). The bridge and its checkout are not touched.

---

## 1. Architecture

```
 launchd, hourly ──► lane.py tick
                      │
   poll feeds         │  conditional GET (ETag / If-Modified-Since)
                      ▼
 1 MECHANICAL    seen before? ─────────────────────────► stop (already handled)
                 older than the window? ───────────────► stop (stale)
                 same link, or same paper id? ─────────► same
                      │ no
                      ▼
 2 EMBEDDINGS    nearest earlier items, last 30 days
                 none at or above 0.62, and none
                 with the same title or cited paper? ──► new
                      │ up to 3 candidates
                      ▼
 3 MODEL         per neighbour, nearest first:
                 same ► same   ·   development ► development   ·   all different ► new
                      │
                      ▼
                 lane.db: item, status, deciding stage, neighbour, score, label
                      │
                      ├──► report      (shadow: compare with what the writers published)
                      └──► watch       (new and development items only, §3.5)
```

"Earlier items" are the published stories in `index/stories` plus the lane's own items.

---

## 2. Why this order

| Stage | Cost per item | Can settle | Cannot settle |
|---|---|---|---|
| Mechanical | microseconds | re-seen items, stale items, same document | the same event from two outlets |
| Embeddings | about 1 ms | "nothing related before" | duplicate against follow-up |
| Model | about 2 s per typical pair, 17 s for the slow ones | duplicate, follow-up, or merely similar | whether a follow-up deserves space |

---

## 3. Contracts

All new code lives in `tools/local/`. Everything is stdlib Python except the embedding process.

### 3.1 Feeds — `sources/feeds.yml`

One entry per feed: `url`, `domain`, `lang`, `streams`, optional `enabled: false`, `window_hours`
(default 48) and `topics` (for a feed that only ever covers one, §3.8). Seeded from the feeds in `sources/registry.yml`; `lang` is `en`, `de` or `fr`. The lane reads this file and
never edits it.

- `tools/feeds.py` gains the item description and GUID (`read_items` returns only title, URL and
  date today). Existing output stays byte-identical. The description comes without what is not about the item:
  a byline (PLOS, APS), a journal citation (PNAS), "The post … appeared first on …", or a repeat of the title.
- Polling: at most 8 hosts at once, one request per host at a time, a generic User-Agent, 25 s
  timeout. Any refusal (4xx, 5xx) backs that feed off for 6 hours; no answer at all is retried next tick. An empty feed is valid (arXiv publishes nothing on
  holidays).
- **Environment.** The job starts with a clean environment. The owner's interactive shell sets
  `CURL_CA_BUNDLE` to a file curl rejects ("cert already in hash table"), which makes every HTTPS
  request fail. `lane.py` drops `CURL_CA_BUNDLE`, `SSL_CERT_FILE` and `REQUESTS_CA_BUNDLE` for its children.

### 3.2 Stage 1, mechanical — `tools/local/mech.py`

In this order:

1. **Seen:** the GUID or canonical URL is in `lane.db` → stop. Nothing is judged twice. A link or GUID that three or
   more differently titled entries of one answer share names a page, not an item: it is ignored, and logged.
2. **Stale:** published before the feed's window → stored as `stale`: never news, but still history to compare
   with. The window counts back from the feed's last good read, so what appeared while the Mac slept or the feed
   failed is news, also when the feed comes back at a new address. An
   undated item uses its first-seen time, except on a feed's first poll, where it is stale. A new version of an old
   arXiv paper (`Announce Type: replace`) is stale too.
3. **Settles `same`:** the same link (`dedup.canon_url`, plus a fragment that is not a tracking one), or the same
   arXiv id or DOI in the link or GUID of both. A stale item settles by link only.
4. **Only nominates the pair for stage 3, whatever its cosine:** a paper id that one of them cites (when it is the
   only one it cites), or the same title (at least 6 words, within 48 hours). Weak evidence never settles: "Comment
   on arXiv:X" is not X, and two earthquakes can have the same title.

**Different-document guard:** two items that both carry arXiv ids or DOIs and share none are never
sent to stage 3 as a pair. This is `dedup._distinct_paper` extended to DOIs.

**Copies and originals:** a copy of an item that is still open is not compared with anything until its original is
settled. Otherwise each could be called the other's duplicate, and neither would be new. Once the original is
settled, later items are compared with its copies too.

### 3.3 Stage 2, embeddings — `tools/local/embed.py`

- Input: title plus the first sentence of the description, at most 400 characters (the rule of
  `dedup.embed_text`).
- Runs as a short-lived process: JSON lines in, vectors out, exit. Its own `uv` environment pins
  `mlx-lm` and the model revision. It does not borrow another tool's environment.
- **The model is told the task:** every text is prefixed with "Retrieve news items that report the same event". The
  vector is the hidden state of the last token, normalised. A golden-vector test, in three languages, pins the result.
- Neighbours: earlier items within 30 days, cosine ≥ 0.62, top 3. Brute force over a few thousand vectors.

### 3.4 Stage 3, model — `tools/local/judge.py`

- One request per pair to the `resident` endpoint: temperature 0, reasoning on, `max_tokens` 2000,
  JSON answer `{"label": …}` checked against the three labels. Reasoning counts against `max_tokens`, so an
  answer cut off (`finish_reason: "length"`) is retried once at 4000. `{"enable_thinking": false}` in
  `chat_template_kwargs` turns reasoning off.
- **Strictly serial.** Parallel requests switch off the model's fast decoding path (measured: about 5
  tokens/s against about 100).
- Both items' title, date and up to 350 characters of description. The prompt wording is the one used
  in the benchmark, kept in one constant.
- **`same` needs two votes:** the reasoned answer and a quick one with reasoning off (0.4 s). It is the only answer
  that can lose a story, and the two make different mistakes. If they disagree the pair is a `development`.
- Nearest neighbour first. Stop at the first `same`. Otherwise `development` if any pair says so.
- Connection refused or two bad answers → `unjudged`, counted as new. The lane reads the resident's state before
  each question and sends nothing while it is stopped or loading, so it never makes the daemon load a model.
- At most 15 minutes of model time per tick. What is left stays `pending` and is settled by the next tick.
- The model has no tools and no shell, so a hostile feed item can at worst earn a wrong label.

### 3.5 Watch — `tools/local/watch.py`

**The question changes.** Today Watch asks "is this true today?", so a standing fact fires again after every
cooldown (`meteoswiss-inca` fired 13 times between 18 May and 18 November). The lane asks "does this item announce it?". An item
is new only once.

- `watches.yml` gains two optional fields, written by the owner: `feeds` (extra feed URLs polled for this
  watch) and `keywords` (patterns, any of which must appear). `query` is ignored by the lane.
- Same cascade, on `new` and `development` items only: keywords, then the cosine between the item and
  `match_when`, then one yes-or-no call with the article text. The cosine is logged and does not gate until
  shadow data gives it a threshold.
- Each item is judged at most once per watch. `due.py` (cooldown) and `fire.py` (notification,
  `last_fired`) are reused unchanged.
- **Limit:** a watch can only react to something a feed carries.

### 3.6 State and report

- `~/Library/Application Support/claude-routines/lane.db`: `feeds` (validators, back-off), `seen` (every GUID and URL
  shown, kept until 60 days after a feed last showed it), `items` with their identity keys, `vectors`, `decisions`
  (every pair judged, with score, label, model id and time). Items are kept 60 days with their description: they are
  the frozen input for phase 2. Raw feed files are not kept; they would add gigabytes and nothing the items lack.
- `lane.py report [--day D] [--days N]`: items per stage, every `same` decision with both titles, which published
  stories the lane had seen, and each published story it had called `same` or `stale`. Published stories come from the
  installed job's clone, and the report warns when they stop before its last day. A story and an item are the same
  document only by link, arXiv id or DOI.

### 3.7 Install

`tools/local/install.sh`, modelled on `tools/bridge/install.sh`. The job runs an installed copy of committed code
(`/usr/local/src/claude-routines-local/code`), never a checkout someone is editing. Published stories come from its own
clone of `main` (`…/data`), refreshed by every tick from the checkout the bridge keeps current, so the job needs no
credentials. A refresh is a hard reset, so it only touches a clone that `install.sh` marked (`git config
lane.private`). `launchd` agent `ch.khalic.routines.lane`, minute 17 of every hour; a tick missed in sleep runs at
wake. A lock file, a rotated log at `~/Library/Logs/claude-routines-lane.log`, `--check` and `--uninstall`.

### 3.8 Topics — `tools/local/topics.py`

- Only `new` and `development` items first seen in the last two days get topics: one or two of the site's 11, the best
  first, in `items.topics`. Empty means not yet; an empty string means asked without a usable answer.
- A feed with `topics` in `sources/feeds.yml` settles its items. The rest are one quick question each, without
  reasoning, asked again with reasoning when the answer holds no topic.
- Topics run after the comparisons and share their 900 s of model time. What is left waits for the next tick. An item
  the model fails on while it is still up is given up, so that it cannot block the older ones.
- The report counts the topics, and lists every published story whose topics share none with the lane's.

---

## 4. Measurements behind the choices (2026-12-28)

### 4.1 The earlier Qwen result was a bad test

The first replay scored Qwen's keep-or-drop at 46% against what the writers published. An Opus control on the
same 80 headline-only cases scored 44%, and the two models agreed with each other on 89%. The key was wrong:
writers drop real developments for space, and that was counted as "duplicate".

### 4.2 Embedding benchmark

515 English feed items from the last 14 days and 797 indexed stories. The top 130 pairs of each of 11
configurations were pooled (290 pairs) and labelled by two independent Opus raters, who agreed on 97%. 282 agreed
pairs form the key: 58 same, 109 development, 115 different.

| Model | Precision on duplicates (AP) | Duplicate in top 3 | in top 5 | Items needing a model call |
|---|---|---|---|---|
| **gte-modernbert-base** | 0.40 | 93% | 98% | **28%** |
| Qwen3-Embedding-4B | 0.40 | 93% | 97% | 39% |
| EmbeddingGemma-300m | 0.44 | 93% | 93% | 86% |
| Qwen3-Embedding-0.6B | 0.39 | 91% | 93% | 34% |
| mxbai-embed-large | 0.36 | 91% | 93% | 53% |
| bge-m3 (today's model) | 0.41 | 88% | 93% | 75% |
| bge-large-en-v1.5 | 0.35 | 88% | 93% | 75% |
| nomic modernbert-embed | 0.33 | 88% | 93% | 63% |
| granite-embedding-r2 | 0.32 | 83% | 91% | 40% |

The recall differences at the top are within sampling noise (58 duplicates). The choice rests on the last column,
size and speed. The last column uses each model's own cut-off, set at its lowest-scoring duplicate.

`bge-m3` running locally reproduces the Worker's stored vectors (cosine ≥ 0.9993 on all 797 stories), so it
remains a drop-in fallback if one shared vector space is ever wanted.

**A key the embedders did not choose.** The pairs above are the ones these models rank highest, so a duplicate they all
miss is not in the key. Four Opus readers therefore went through two weeks (879 entries) without any scores and listed
every link they saw. They found all 50 known duplicates that involve a feed item, and 213 new pairs. Two raters labelled
those blind, mixed with known pairs and decoys, and agreed on 278 of 291. The key now has 91 `same` pairs in those two
weeks, and 46 entries repeat an earlier one. What counts is whether an item gets at least one of
its duplicates shown to the model:

| Model | Size on disk | Repeats caught, at 300 questions for 515 items |
|---|---|---|
| Harrier-OSS 27B (4-bit) | 54 GB (17 GB in memory) | 45 of 46 |
| Qwen3-Embedding-8B, Qwen3-Embedding-4B | 8 GB, 2 GB | 44 of 46 |
| **gte-modernbert-base** | 0.3 GB | **44 of 46; 43 at the old cut-off 0.72, 45 at 0.70 (353 questions)** |
| gte on the title plus a line about the event written by the resident Qwen | – | 44 of 46 |
| bge-m3, EmbeddingGemma 300m | – | 38 of 46 |
| EmbeddingGemma 2 | 1.5 GB | 34 of 46 |

So a bigger embedder with more world knowledge adds at most one item, and the cut-off went from 0.72 to 0.70. The item
still missed needs that knowledge: "M 5.4 - 75 km ENE of Dingxi, China" is the "Gansu earthquake". The resident Qwen does
match the two once it is shown them.

### 4.3 Cascade

| Check | Result |
|---|---|
| Cut-off 0.70 on the pairs the embedders chose | keeps all 58 duplicates and all 109 developments |
| Cut-off 0.70 on the pairs the readers found | keeps 25 of 41 duplicates and 71 of 149 developments; most of the rest belong to items that reach another duplicate |
| Qwen, both votes, on those 41 duplicates | 14 `same`, 21 `development`, 6 `different`; the last two are nearly all reactions to an event |
| Qwen, reasoning on, all 282 pairs | 48 of 56 `same` answers right with the different-document guard; finds 48 of 58 duplicates |
| Qwen, reasoning off, all 282 pairs | 35 of 38 `same` answers right with the guard; finds 35 of 58 |
| **Both must say `same` (what is built)** | **33 of 36 right; finds 33 of 58; none of the 109 developments is called `same`** |
| What it misses | reactions and interviews around one event, kept as `development`: clutter, not a loss |
| Time, reasoning on | mean 4.7 s per pair on a busy machine, median 2.2 s, 95th percentile 16.8 s |

An earlier version of this table reported 25 of 26 for reasoning on. That was a sample with 30 pairs of each label;
the full set has fewer duplicates among the pairs, and the figure did not hold.

Limits: these are the hardest pairs by construction, one holiday-period day of feeds, and labels from one model
family. The cut-off and the two-vote rule were chosen on these same pairs, so expect somewhat worse on new ones. The
shadow period is the test.

**First live run with the model, 2026-12-28.** From an empty state file, 36 of 42 feeds answered and gave 1,627 items:
1,412 already old, 176 `new`, 15 `development`, 24 `same`. 93 pairs took 349 s of model time, and the whole tick 378 s.
The second tick, straight after, took 20 s, found one item and asked the model nothing. Of the 24 `same`, one is wrong
(the FIA pair the benchmark also gets wrong), and one is doubtful: China threatening countermeasures against the US chip
law, matched to its warning two days earlier. Of the 21 stories published in that window, the lane had the same document
for 2.

### 4.4 Topics

300 items the lane first saw on 2026-12-28, labelled blind by two Opus raters. They gave the same main topic on 299,
which shows the rules are clear, not that the labels are true: both raters are the same model.

| Method | Main topic right |
|---|---|
| Embeddings, vote of the ten nearest published stories | 58%; 49% of the 164 from feeds with mixed topics |
| Embeddings, linear classifier trained on published stories | 67%; 60% of the 164 |
| Embeddings, the same trained on labelled feed items too (ten-fold) | 83%; 70% of the 164 |
| Qwen3-Embedding-0.6B told to classify by topic: vote / with labelled items | 82% / 88%; 70% / 78% of the 164 |
| Qwen3-Embedding-4B, the same | 83% / 90%; 76% / 82% of the 164 |
| Qwen3-Embedding-8B, the same | 83% / 90%; 74% / 82% of the 164 |
| Harrier-OSS 27B, the same, with labelled items | 80% of the 164 |
| Qwen, no reasoning, all 299 items | 280 (94%); 291 (97%) counting a rater's second topic |
| **Feed's own topic, then Qwen (what is built)** | **281 of 299: all 135 settled by feed, 146 of the 164 left to Qwen (89%)** |
| Time | mean 0.4 s per item, 5 s for the few asked again with reasoning |

Most of Qwen's misses swap the two topics of an item that has both (science and health).

Why embeddings do worse was checked in three places:

- **The embedder is right.** On 160 texts our vectors match the reference PyTorch implementation (cosine 1.0000).
- **The model was not told the task.** The first comparison gave no model a topic instruction. With one ("Classify the
  news item by its main topic"), the 0.6B Qwen embedder goes from 51% to 82% on the vote among published stories. Its
  4B and 8B siblings add one point, and the 27B Harrier does no better, so the instruction matters and the size hardly
  does. `gte-modernbert-base` takes no instruction.
- **The examples were wrong too.** Published stories do not resemble feed items: 28 are about sport, and most papers are
  about AI. Labelled feed items as extra examples lift every model.

By itself no embedder reaches Qwen on the feeds with mixed topics (82% against 88–89%). One before Qwen would help a
little: if Qwen3-Embedding-4B settles the half it is surest of, 286 of 299 are right instead of 280 (on the mixed feeds
+3.4 points, 90% interval 0.6 to 6.5; that half was chosen on the same items). That is not built: it adds a second model
and a set of examples to maintain for about six items in 300. The topic line in the report (§5) shows whether it is needed.

The check also found bylines, citations and boilerplate in the descriptions (51 of the 300 texts). Removing them does
not change the topics, but it does matter for dedupe: the citation line every PNAS item carries put two unrelated
items (a retrospective and the issue's table of contents) at 0.75, above the cut-off. Without it they are at 0.55.

### 4.5 Coverage of the English feeds

- 60 feeds tried, 48 answered. 31 of those support cheap re-checks (HTTP 304).
- **English only caps the reach.** At most 26% of the News stories published in November and December came from a
  domain with an English feed (37% across all desks). The rest is mostly admin.ch, SRF, Le Temps, RFI and RTS.
- Busy feeds roll over within a day (Al Jazeera shows 25 items, all from today), so a long sleep loses items.

### 4.6 German and French

21 feeds were added (8 German, 13 French), which makes 63. The set for this comparison is 455 items of three days: 219
French, 162 German, 74 English. Two readers listed the repeats without scores, and two raters labelled the pairs blind;
they agreed on 507 of 520. 353 pairs are `same`, 225 of them across two languages. 113 items repeat an earlier one, and
for 46 of those every earlier copy is in another language.

| Model | Repeats shown to the model, at 350 / 500 questions | Only a foreign-language copy, at 500 | English set of §4.2 |
|---|---|---|---|
| bge-m3 | 93 / 104 of 113 | 41 of 46 | 40 of 46 at 414 questions |
| Qwen3-Embedding-0.6B | 84 / 96 | 35 | not measured here |
| **Qwen3-Embedding-4B** | **95 / 104** | **40** | **44 of 46 at 253 questions** |
| gte-modernbert-base | English only | – | 45 of 46 at 353 questions |

bge-m3 and the 4B model tie on three languages; the 4B model wins clearly on English, so it is the one built. At its
cut-off of 0.62 it asks 504 questions for the 455 items and shows 104 of the 113 repeats. Shorter vectors (1,024, 768 or
512 numbers) ask more questions for the same result, so the full length is kept.

The set is dominated by one story, the US strikes on Cuba, so it says more about a big news day than about a quiet one.
At most two `same` pairs per item went into the benchmark file ("by": "three languages", 330 pairs).

Qwen was asked about 114 of the new pairs (45 `same`, 40 or 41 `development`, 29 `different`), with both votes: 38 of its
44 `same` answers are right, and it finds 38 of the 45 duplicates. The six wrong ones are all developments of the same
story, the strikes on Cuba, and none is an unrelated item. In English it called none of 109 developments `same`, so it
is less careful across languages. That is one reason the writers see repeats marked, not hidden.

**First run with 63 feeds, 2026-12-28.** 1,196 items first seen, 814 of them already old. Qwen answered 347 questions in
901 s, its limit for one tick, and left 60 items for the next. The whole tick took 995 s; that is the backlog of 21 new
feeds, not a normal hour. The News sheet built from it (27 hours) has 297 stories, 16 of them marked as repeats and 36
with article text; its list is 29,500 characters. In a trial of one article per outlet, 18 of 28 gave the Mac a full text.

---

### 4.7 Hosted models (2026-12-29)

The owner does not want models on the Mac during the day, and wants a live feed. TensorX was the first choice and is at
capacity. OpenRouter serves both models the Mac runs.

- **Similarity**, on the 858 labelled pairs of the fixture. At 0.62 the Mac's 4-bit copy keeps 249 of 275 `same`, 243 of 383
  `development` and 124 of 200 `different`. The hosted model keeps 250, 254 and 125 at 0.60, which is the cut-off for it.
  The two copies' vectors of one text have a median cosine of 0.967, so they are stored under two names and never mixed.
- **Judge**, on 120 pairs, 40 per label, with the unchanged prompts: 35 called `same`, 30 of them right, of 40. Ten misses
  became `development`, which keeps the story. 171 requests, 1.8 s per pair, $0.008.
- **Topics**, on 299 items: main topic right for 274 (92%), one a rater gave for 288. $0.004.
- **One whole tick** on a copy of the live state: 354 requests, 350 s, $0.01.
- **Free models** were tried and left out: overloaded (GLM 5.3, both Gemma 4), gone (Nemotron 3 Ultra), or minutes per answer
  without a usable one (Nemotron 3.5 Super VL and Lightning). opencode's free models refused with "Free usage limit reached".
- **Gemini 4 Hydrogen** on the owner's Google plan judged 105 of the 120 right in batches, 8 of 46 `same` wrong. 20 calls of
  30 pairs took 2% of the weekly limit. Left out: scheduled use of that plan is not clearly allowed.

## 5. Gate from shadow to live

Two weeks of hourly ticks, then all of:

- At least 95% of `same` decisions are right, over all of them or a random 100. (The benchmark gives 33 of 36 on hard
  pairs, so this is not met yet.)
- No published story was marked `same` or `stale` by the lane while being genuinely new.
- 95% of ticks finish within 2 minutes, with no memory-pressure event in mlxctl during a tick.
- Watch: every synthetic test item fires, and no real item fires wrongly.
- Topics: on at least 90% of the documents both have, the lane shares a topic with the writer.

**Changed on 2026-12-28 by the owner:** the switch does not wait for these two weeks. German and French come first, then
News switches alone, and the other four desks follow after a few good editions. The lane's output goes to the writers as a desk sheet in git, with repeats marked and not
hidden, so a wrong `same` cannot lose a story. The points above stay as what the report is read for. The cloud Watch
trigger is disabled, not deleted: that is the rollback.

---

## 6. Slices (one agent, this branch, in order)

Run `python3 -m unittest discover -s tools/tests` before every commit. Nothing is pushed or merged by the agent.

- **S1 — feeds and mechanical stage.** `feeds.yml`, the `feeds.py` extension, polling, `lane.db`, `mech.py`. Done
  when two ticks in a row on live feeds judge nothing twice.
- **S2 — embeddings and judge.** `embed.py` with its pinned environment, `judge.py`, and the labelled pairs as a
  fixture with `bench.py`. Done when `bench.py` reproduces §4.3.
- **S3 — report and install.** `lane.py report`, `install.sh`, runbook in `ARCHITECTURE.md`. Done when the shadow
  job runs unattended for a day.
- **S4 — Watch (when there is a watch to build it for).** The two new fields, `watch.py`, a synthetic feed for tests. Done when a synthetic item fires in a
  temporary repository and a repeat of it does not.
- **S5 — topics.** Built 2026-12-28 (§3.8, §4.4).
- One cold review of the whole branch before the owner merges.

---

## 7. Open for the owner

1. ~~The two existing watches.~~ Both removed on 2026-12-28 at the owner's request (`meteoswiss-inca` was legacy,
   `smoke-test-anthropic-opus-4` was a test). `watches.yml` is empty, so S4 waits for the first watch worth having.
2. ~~German and French feeds.~~ Added on 2026-12-28 (§4.6).

## 8. Later phases

**Phase 2, choose the writer:** candidates replay the frozen inputs of §3.6 and are compared with the published
edition. **Phase 3, switch desk by desk,** with the cloud Claude run as standby. Each gets its own plan.

## 9. Out of scope

Web search; moving the writers or the evaluator; changing the cloud dedupe, its thresholds or stored vectors; any
change to the bridge; a resident service.
