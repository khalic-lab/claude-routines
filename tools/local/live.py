"""The live feed: one entry per story, written when the story comes in and kept current after that.

    step(conn, feeds, now, client)   one pass, after the lane has settled its items
    view(conn, feeds, now)           what the page shows, as a dict

An edition is written once. An entry here lives: a later report either changes nothing (one more outlet), or
adds a dated update and, when it matters, rewrites the entry so it is always the whole story as known now.

Five questions, each to the writer model, each checked before its answer counts:

    choose   how much each of this pass's stories matters, and which belong to an entry already there
    settle   the same for the ones that matter, all in one view: which are one story, which make the day
    write    the entry, from the articles themselves
    update   whether the new reports add anything, and what
    proof    each sentence against the passage it rests on; what is wrong is corrected before it is stored

Nothing disappears silently: what is not written up stays in the view as a headline with its link. An
answer that fails its check is asked for once more with the reason; failing again, the story waits for the
next pass, GIVE_UP times. The feed is News only for now (SLUG).
"""
import concurrent.futures
import datetime as dt
import html
import json
import os
import re
import time
import urllib.error
import zoneinfo

import desk_sheet
import lane
import state

SLUG = "news"
ZONE = zoneinfo.ZoneInfo("Europe/Zurich")
WINDOW = dt.timedelta(hours=36)      # an item older than this is not taken up any more
ALIVE = dt.timedelta(hours=72)       # an entry with no news for this long takes no more updates
SHOWN = dt.timedelta(hours=72)       # and leaves the page
BATCH = 20                           # stories judged in one question
A_DAY, A_PASS = 28, 2                # new entries in 24 hours; what one pass may add when the day is full
ARTICLES, ARTICLE_CHARS = 4, 5000    # read for one entry
AT_ONCE = 4                          # entries written at a time
GIVE_UP = 3
WIDE = 5                             # a story in so many outlets gets its entry, whatever the model says
OWN = 4                              # and two that each are in so many, and that the lane kept apart, stay two
SPARE = 3                            # outlets tried beyond ARTICLES when a page has no readable text
QUOTE_WORDS = 40
PASS_TIME = 15 * 60                  # seconds; what is not done by then waits for the next pass
RESERVE = 1.0                        # US dollars of the month's budget kept for the lane itself
TITLE_CHARS, WORDS_FIRST, WORDS_UPDATED = 90, (20, 180), (20, 220)
LEFT_OUT = 400

SCHEMA = """
CREATE TABLE IF NOT EXISTS live_entries (
  id INTEGER PRIMARY KEY, opened TEXT NOT NULL, moved TEXT NOT NULL, touched TEXT NOT NULL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS live_items (
  item INTEGER PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE, entry INTEGER, what TEXT NOT NULL,
  tries INTEGER NOT NULL DEFAULT 0, at TEXT NOT NULL);
"""
# live_items.what: used (in an entry), left (not written up), waiting (tried, to be tried again),
# apart (the writer said it is another event than the entry it was put into: judged again, and joined to nothing)

READER = """The reader lives in Switzerland (canton of Vaud) and works in software. This feed is their only contact with the news: they see no other source. They want to be fully up to date without scrolling, so the feed must be complete on what matters and must end."""

CHOOSE = READER + """

You get CANDIDATE stories from news feeds and the OPEN ENTRIES already in the feed. For each candidate decide two things.

1. "entry": the number of the open entry it belongs to, when it is about the same event or the same running story (a reaction, a consequence, a new figure). Or "with": the number of an earlier candidate it belongs to. Otherwise null for both. The reactions to an event, the markets after it, its legal side and its background belong to it, whichever country they come from. Two separate events are two stories, also when they share a region, a war, a person or a cause: a toll in Gaza and a protest in Beirut are two.
2. "grade":
   3 = everybody should know this today: war and peace, a head of government changing, a disaster with many deaths, a decision that changes life in Switzerland
   2 = a well-informed person would want to know: a government, parliament or court decision, an election, a serious accident or crime with wider meaning, a notable economic change, an important Swiss or Vaud story, a foreign decision or pressure aimed at Switzerland
   1 = real news, but nothing is lost by not reading it: a local incident, a routine statement, a minor figure
   0 = not news: a feature, an opinion, an interview, a listicle, a preview, a year-end review, a service text, celebrity gossip, a routine sports result
Be strict: on a normal day about one story in eight is a 2 or a 3. Many outlets reporting it is a sign that it matters. Sport is 0, whoever wins: the reader does not want it. Only what is news beyond sport counts, such as deaths, a crime or a political decision. AI, science papers and cybersecurity have their own editions: 2 only when they are general news.

Answer with JSON only: {"stories":[{"n":1,"entry":null,"with":null,"grade":0}, ...]} with one object for every candidate, in order."""

SETTLE = READER + """

You get PICKED stories, which already passed a first look, and the OPEN ENTRIES already in the feed. Decide two things.

1. Which are one story. The same event told from another angle is one story: a strike, the reactions to it, the markets after it, its legal side. So is a later step of the same event. Two separate events of one long conflict, one region or one long debate are two stories: a toll in Gaza and a protest in Beirut, a court case about a fire and new rules for bars. No event gets two entries: look through the picked stories and the open entries once more for reactions, consequences and background of the same event.
2. Which to keep. The reader wants the day's news complete and short: what a well-informed person must know, and what matters for living in Switzerland. Leave out what is only local, only a statement, only a forecast, or only of interest where it happened.
Switzerland comes first at equal weight. On a normal day about a third of the entries are Swiss: a federal or cantonal decision, a change in cost, health, work or transport, a foreign decision or pressure aimed at Switzerland, its economy or its products. A new figure or one more clash in a distant conflict gives way to those.

Answer with JSON only:
{"same":[{"n":4,"with":1},{"n":7,"entry":12}], "keep":[9,1,3]}
"same": each picked story that belongs with an EARLIER picked story ("with") or with an open entry ("entry"). "keep": the other stories worth an entry, the most important first, at most %d."""

RULES = """You write one entry of a personal news feed in plain English. The reader reads nothing else about this story.
Rules:
- Use ONLY facts stated in the SOURCES. Add nothing from memory: no background, no first names, no titles, no dates the sources do not give.
- Who says it: name the person or body the source names for that very statement. A claim by an interested party (government, army, company, party) stays its claim, also in the title. When the source says it impersonally, name the outlet or nobody.
- When it happened: give the day the source's text gives ("on Monday"). The date a report was published is not the day of the event: if the text gives no day, give none.
- One event, one day, one sentence: do not join what happened on two days, or in two places, under one verb. Every toll carries its day. "New" and "more" are for what happened later, not for what was reported later.
- When two sources contradict each other, say in the text who says which. Do so only when they give different values for the same thing: dead and injured are different things.
- Give the main fact of every source, and what the person or country the story is about answers or denies. If they deny it, the title says who claims it, and does not state it.
- Keep the words that limit a statement, in the title too: only, if, may, inside, reportedly. One border crossing is not the border; a first with only domestic parts is not a first.
- Say who killed or struck, according to whom. Say who a person, a group or a place is when first named. For a conviction, name the crime.
- The title tells one event, the most important thing that happened, not the latest reaction to it, and says no more than the body.
- A live ticker or a round-up tells of several events: take from it only what belongs to the event of this entry.
- Describe people and parties neutrally. No label the sources do not use. Put a loaded word ("terrorist", "final", "precision strike") in quotation marks with who said it.
- Sources are in several languages. Translate faithfully, into words an English reader understands, with places and names as English papers write them. A quotation keeps its exact meaning.
- After every sentence, cite the sources it rests on, like [2] or [2][5]. A citation is a mark, never a name: not "[1] reported".
- Write about the event, never about the sources: not when they were published, not how much of them you were given, not what they leave out.
- Start with what happened. No filler, no opinion, no "it remains to be seen", no advice."""

FIRST = RULES + """
Return JSON only:
{"title": "what happened, in at most 12 words, sentence case, no full stop",
 "body": "60 to 130 words, fewer when the sources say little, a citation after every sentence; more than 80 words are two paragraphs, separated by \\n",
 "why": "one sentence on what this changes and for whom, with its citation, only if the sources say it and the body does not; else null",
 "unknown": "one sentence on something important that the sources themselves call unknown, unconfirmed or disputed; else null",
 "other": [numbers of the sources that are about another event; they get an entry of their own, so say nothing of them here; usually empty]}
If the sources do not hold enough to tell what happened, return {"title": null}."""

UPDATE = RULES + """
You get the ENTRY as published and NEW SOURCES. Decide whether they tell a reader of the entry anything they should know.
- "none": the same facts again, a reaction without consequence, background, comment.
- "minor": a detail worth adding: a better figure, a name, a reaction that matters.
- "major": the story has moved: a decision, a new event, a much changed figure, something important in the entry that turns out wrong.
If a new source contradicts the entry, the body says who says which.
The body stays the whole story for someone who reads it for the first time. Make room by dropping comments, background and lesser figures, never what happened: an attack, its dead, a break between two countries, a decision stay in.
Return JSON only:
{"change": "none" or "minor" or "major",
 "update": "what is new since the entry, 12 to 45 words, with citations, or null",
 "title": "the title, changed only if it is no longer right",
 "body": "the whole entry, brought up to date, 60 to 160 words, a citation after every sentence; more than 80 words are two paragraphs, separated by \\n; keep the citations of what you keep",
 "why": "as in the entry, or changed, or null",
 "unknown": "something important that the sources themselves call unknown, unconfirmed or disputed; else null",
 "other": [numbers of the new sources that are about another event; they get an entry of their own, so say nothing of them here; usually empty]}
With "none", every other field but "other" is null."""


PROOF = """You are the fact-checker of a news feed. You get an ENTRY, cut into numbered sentences, and the SOURCES it was written from. Its reader sees nothing else, so what misleads them must be found.

For EVERY numbered sentence:
1. "quote": copy, word for word and in its own language, the one passage of a source that the sentence rests on (at most %d words). null if there is none.
2. "source": the number of that source.
3. "wrong": null if the sentence says the same as the source. Else, in one short sentence, what is wrong and what is right. Look for:
   - speaker: the source has somebody else saying it, or says it impersonally, or it is a claim of one side and the sentence gives it as fact
   - day: the sentence gives a day or an order of events that the source's text does not give (the date the report was published is not the day of the event)
   - conflict: the sentence says that reports disagree, but they give different things (dead and injured, two different days) or have the same origin
   - scope: the sentence or the title says more than the source: a limiting word is gone (only, if, may, inside, reportedly), one crossing became the border, two events on two days became one, an offer is "rejected" when the country denies rejecting it
   - order: something older is told as new, or as happening after or because of something it came before
   - actor: people were killed or hurt and the source says by whom, but the sentence does not
   - meaning: a wrong translation, or words an English reader would misread
Then for the whole entry:
4. "missing": the facts whose absence misleads the reader: the main fact of a source, a denial by the person or country the entry is about, who else judges a doubted figure to be right, a reported cause, the crime behind a sentence. At most 2, each {"source": n, "quote": "word for word", "why": "one short sentence"}. Usually empty.
Do not report style, or details that change nothing.

Answer with JSON only: {"sentences":[{"n":1,"quote":"...","source":1,"wrong":null}, ...],"missing":[]}""" % QUOTE_WORDS


class Unusable(ValueError):
    """The model's answer fails its check; the text says how."""


class Late(OSError):
    """The pass has used its time."""


class _Pass:
    """The client during one pass. Once the service has failed, or the time is up, nothing more is asked: the
    job must be over before its next start, and a dead service answers slowly."""

    def __init__(self, client):
        self._client, self._end, self.down = client, time.monotonic() + PASS_TIME, None

    def write(self, body):
        if self.down is None and time.monotonic() > self._end:
            self.down = Late("the pass took more than %d minutes" % (PASS_TIME // 60))
        if self.down is not None:
            raise self.down
        try:
            return self._client.write(body)
        except urllib.error.HTTPError:           # about this one request
            raise
        except OSError as exc:
            self.down = exc
            raise


# --- checks --------------------------------------------------------------------------------

_CITE = re.compile(r"\s*\[(\d+(?:\s*,\s*\d+)*)\]")
_NUMBER = re.compile(r"\d+(?:[.,'’\u00a0\u202f ]\d{3})*(?:[.,]\d+)?")


_BIG = re.compile(r"[\s\u00a0\u202f-]*(?:mio|mia|mrd|million|milliard|billion|mille|tausend|thousand|bn\b|m\b|k\b)", re.I)


def _figures(text):
    """[(the number as written, whether a word such as "million" follows)]"""
    text = _CITE.sub(" ", text or "")
    return [(m.group(0), bool(_BIG.match(text, m.end()))) for m in _NUMBER.finditer(text)]


def _core(m):
    """1.2 (million) and 1'200'000 have the same core."""
    return re.sub(r"[^\d]", "", m).strip("0")


def numbers(text):
    """The numbers in a text as plain digits, so 75,000 and 75'000 and 75 000 are one."""
    out = set()
    for m, _ in _figures(text):
        plain = re.sub(r"[^\d]", "", m)
        out.add(plain.lstrip("0") or "0")
        out.update(p.lstrip("0") or "0" for p in re.split(r"[^\d]+", m) if p)
    return out


def loose_numbers(text, sources):
    """Numbers the text states and no source does. Small ones are often words in the source ("deux morts"),
    and a figure such as 1.2 million can be 1'200'000 there: both forms count."""
    given, written_out, in_words = set(), set(), set()
    for s in sources:
        given |= numbers(s)
        for m, big in _figures(s):
            if big:
                in_words.add(_core(m))
    written_out = {_core(g) for g in given if len(g) >= 4}
    out = []
    for m, big in _figures(text):
        plain = re.sub(r"[^\d]", "", m).lstrip("0") or "0"
        if len(plain) == 1 or plain in given or (len(plain) == 2 and int(plain) <= 12):
            continue
        if _core(m) and (_core(m) in written_out if big else len(plain) >= 4 and _core(m) in in_words):
            continue
        out.append(m.strip())
    return out


def cited(text):
    return {int(n) for group in _CITE.findall(text or "") for n in re.split(r"\s*,\s*", group)}


_STOP = re.compile(r"(?<!\bSt\.)(?<!\bMr\.)(?<!\bDr\.)(?<!\bNo\.)(?:(?<=[^A-Z.][.!?])|(?<=[.!?][”\"»])|(?<=\]))\s+(?=[A-Z“\"«])")


_AS_NAME = re.compile(r"(?:^|[:;]\s+|\b(?:and|as|but|by|from|in|source|that|to|while)\s+)\[\d+\](?:\s*\[\d+\])*\s+[a-z]\w+", re.M)


def _sentences(body):
    """A sentence ends where a capital follows; its citation may follow the stop."""
    return [s for para in body.split("\n") for s in _STOP.split(para.strip()) if s]


def _uncited(body):
    return [s for s in _sentences(body) if len(s.split()) >= 5 and not _CITE.search(s)]


def check(doc, texts, words):
    """Raise Unusable unless the entry says only what can be traced. `texts` is {source number: text}."""
    title, body = doc.get("title"), doc.get("body")
    if not isinstance(title, str) or not isinstance(body, str) or not title.strip() or not body.strip():
        raise Unusable("title and body must be texts")
    if len(title) > TITLE_CHARS:
        raise Unusable("the title is longer than %d characters" % TITLE_CHARS)
    for k in ("why", "unknown", "update"):
        if doc.get(k) is not None and not isinstance(doc[k], str):
            raise Unusable("%s must be a text or null" % k)
    json.dumps(doc, ensure_ascii=False).encode()          # half a character pair cannot be stored: a ValueError
    size = len(_CITE.sub("", body).split())
    if not words[0] <= size <= words[1]:
        raise Unusable("the body has %d words" % size)
    every = " ".join(doc.get(k) or "" for k in ("body", "why", "unknown", "update"))
    strange = cited(every) - set(texts)
    if strange:
        raise Unusable("there is no source %s" % ", ".join(map(str, sorted(strange))))
    bare = _uncited(body)
    if bare:
        raise Unusable("no citation after: %s" % bare[0][:120])
    name = _AS_NAME.search(body)
    if name:
        raise Unusable("a citation is used as a name: %s" % name.group(0).strip())
    loose = loose_numbers(title + " " + every, texts.values())
    if loose:
        raise Unusable("not in any source: %s" % ", ".join(sorted(set(loose))[:5]))


def _apart(answer, numbers):
    """The numbers of the sources the writer calls another event's."""
    other = answer.get("other") or []
    if not all(isinstance(n, int) for n in other) or not set(other) <= set(numbers):
        raise Unusable('"other" must be a list of numbers of the sources given')
    used = cited(" ".join(answer.get(k) or "" for k in ("body", "why", "unknown", "update"))) & set(other)
    if used:
        raise Unusable('source %d is in "other", so the entry must not cite it' % min(used))
    return set(other)


# --- the model -----------------------------------------------------------------------------

def ask(client, system, user, good, since=(), tokens=12000):
    """The checked answer. `good(answer)` returns what is kept or raises Unusable; then the model is told
    why and asked once more. Raises Unusable when that fails too, OSError when the service does. `since` is
    what was said after the question, as (role, text)."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    messages += [{"role": role, "content": text} for role, text in since]
    for last in (False, True):
        got = client.write({"messages": messages, "max_tokens": tokens, "temperature": 0.2,
                            "response_format": {"type": "json_object"}, "reasoning": {"effort": "low"}})
        text = ""
        try:
            text = got["choices"][0]["message"].get("content") or ""
            answer = json.loads(text[text.index("{"):text.rindex("}") + 1])
            if not isinstance(answer, dict):
                raise Unusable("not an object")
            return good(answer)
        except (Unusable, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            why = str(exc) if isinstance(exc, Unusable) else "not the JSON asked for"
        if last:
            raise Unusable(why)
        messages += [{"role": "assistant", "content": text or "(empty)"},
                     {"role": "user", "content": "That answer cannot be used: %s. Give the corrected JSON." % why}]


def _flat(text):
    return " %s " % " ".join(re.findall(r"\w+", (text or "").lower()))


def proofread(client, doc, shown):
    """What is wrong with a written entry, as lines for its writer; [] when nothing is. For each sentence the
    model must copy the passage it rests on, and a passage that stands in no source counts as none."""
    said = ["TITLE: " + doc["title"]] + _sentences(doc["body"])
    said += ["%s: %s" % (k.upper(), doc[k]) for k in ("why", "unknown", "update") if doc.get(k)]
    given = _flat(shown)

    def found(quote):
        parts = [_flat(p) for p in re.split(r"\.{3}|…", quote)] if isinstance(quote, str) else []
        return any(p.strip() for p in parts) and all(p in given for p in parts if p.strip())

    def good(answer):
        got = {x.get("n"): x for x in answer.get("sentences") or () if isinstance(x, dict)}
        if not set(range(1, len(said) + 1)) <= set(got):
            raise Unusable("one object for each of the %d sentences is needed" % len(said))
        out = []
        for n, sentence in enumerate(said, 1):
            if got[n].get("wrong"):
                out.append('"%s": %s' % (sentence, got[n]["wrong"]))
            elif n > 1 and not found(got[n].get("quote")):      # the title rests on the whole
                out.append('"%s": no passage of a source says this' % sentence)
        for x in (answer.get("missing") or ())[:2]:
            if isinstance(x, dict) and found(x.get("quote")):
                out.append('Missing, source [%s] says "%s": %s' % (x.get("source"), x["quote"], x.get("why")))
        return out
    return ask(client, PROOF, "ENTRY\n%s\n\n%s" % ("\n".join("%d. %s" % x for x in enumerate(said, 1)), shown), good)


def _corrected(client, system, user, doc, answer, shown, good):
    """The entry after its proofreading. One with a known mistake that is not corrected is not used."""
    wrong = proofread(client, doc, shown)
    if not wrong:
        return answer
    return ask(client, system, user, good, since=(
        ("assistant", json.dumps(doc, ensure_ascii=False)),
        ("user", "A fact-checker compared this with the sources:\n- %s\n\nCorrect each point from the sources, or cut the "
                 "sentence. Add a missing fact in few words. Change nothing else. Give the whole JSON again." % "\n- ".join(wrong))))


# --- gathering -----------------------------------------------------------------------------

def _entries(conn, since):
    return {r["id"]: dict(json.loads(r["doc"]), id=r["id"], opened=r["opened"], moved=r["moved"], touched=r["touched"])
            for r in conn.execute("SELECT * FROM live_entries WHERE touched >= ? ORDER BY moved DESC", (state.iso(since),))}


def _own(feeds, never):
    """The feeds of this desk, without the outlets the reader refuses."""
    return {n: f for n, f in feeds.items()
            if SLUG in f.get("streams", ()) and not n.startswith("arxiv-") and f.get("domain") not in never}


def _groups(conn, feeds, now, became):
    """The desk's items of the last days, one list per story, oldest first, each with the numbers of all items
    tied to it. The lane's verdicts are the ties, also through something that is not in the list itself: a story
    already published, an item of another desk, an older one."""
    rows = {"i:%d" % r["id"]: r for r in conn.execute(
        "SELECT * FROM items WHERE first_seen BETWEEN ? AND ? AND status IN (?,?,?)",
        (state.iso(now - ALIVE), state.iso(now), state.NEW, state.DEVELOPMENT, state.SAME)) if r["feed"] in feeds}
    original, parent = lane.originals(conn), {}

    def top(ref):
        while parent.setdefault(ref, ref) != ref:
            parent[ref] = ref = parent[parent[ref]]
        return ref
    for ref, r in rows.items():
        ties = [ref]
        if r["status"] in (state.SAME, state.DEVELOPMENT) and r["match"]:
            ties += [r["match"], original(r["match"])]
        for t in ties + [became[t] for t in ties if t in became]:
            parent[top(t)] = top(ref)
    groups = {}
    for ref in parent:
        items, tied = groups.setdefault(top(ref), ([], []))
        if ref in rows:
            items.append(rows[ref])
        if ref.startswith("i:"):
            tied.append(int(ref[2:]))
    return [(sorted(items, key=lambda r: (r["at"], r["id"])), tied) for items, tied in groups.values() if items]


def _sport(conn, items, tied):
    """Nothing but sport, by the labels of all the reports tied to the story: the feed leaves it out."""
    labels = [set(t.split(",")) for i in range(0, len(tied), 500) for (t,) in conn.execute(
        "SELECT topics FROM items WHERE id IN (%s)" % ",".join("?" * len(tied[i:i + 500])), tied[i:i + 500]) if t]
    labels += [{"sports"} for r in items if re.match(r"s:\d{4}-\d\d-\d\d-sports-", r["match"] or "")]
    return 2 * sum("sports" in x and x <= {"sports", "switzerland"} for x in labels) > len(labels)


def gather(conn, feeds, now, became=()):
    """The stories with something not handled yet: [{items: [rows, oldest first], fresh: [rows], entry: id or None}].

    A story left out before comes back when another report joins it, and is judged again on all of them."""
    since = state.iso(now - WINDOW)
    done = {r["item"]: r for r in conn.execute("SELECT * FROM live_items")}
    alive = _entries(conn, now - ALIVE)
    out = []
    for items, tied in _groups(conn, feeds, now, became):
        fresh = [r for r in items if r["first_seen"] >= since
                 and (r["id"] not in done or done[r["id"]]["what"] in ("waiting", "apart"))]
        apart = [r for r in fresh if r["id"] in done and done[r["id"]]["what"] == "apart"]
        if apart:
            out.append({"items": apart, "fresh": apart, "parts": [apart], "alone": True, "entry": None})
            gone = {r["id"] for r in apart}
            items, fresh = [r for r in items if r["id"] not in gone], [r for r in fresh if r["id"] not in gone]
        if not fresh:
            continue
        homes = {done[i]["entry"] for i in tied if i in done and done[i]["entry"] in alive}
        # In many outlets it may be more than a result, a disaster in a stadium: the model has a look.
        if not homes and len(_domains(items)) < WIDE and _sport(conn, items, tied):
            continue
        out.append({"items": items, "fresh": fresh, "parts": [items], "alone": False,
                    "entry": max(homes, key=lambda h: (alive[h]["touched"], h)) if homes else None})
    out.sort(key=lambda s: s["items"][0]["at"])
    return out


def _domains(items):
    return list(dict.fromkeys(r["domain"] or r["feed"] for r in items))


def _candidate(n, story):
    first = max(story["items"], key=lambda r: len(r["summary"] or ""))
    outlets = _domains(story["items"])
    others = [r["title"] for r in story["items"] if r["id"] != first["id"]][:2]
    return "%d. [%d outlet%s: %s] %s -- %s%s" % (
        n, len(outlets), "s" * (len(outlets) > 1), ", ".join(outlets[:5]), first["title"],
        (first["summary"] or "")[:240].replace("\n", " "), "".join(" / " + t for t in others))


def _opened(entries):
    return "\n".join("%d. %s" % (e["id"], e["title"]) for e in entries.values()) or "(none)"


def _choose(client, part, entries):
    def good(answer):
        got = {s.get("n"): s for s in answer.get("stories") or () if isinstance(s, dict)}
        if set(got) != set(range(1, len(part) + 1)):
            raise Unusable("one object for each of the %d candidates is needed" % len(part))
        for n, s in got.items():
            if s.get("grade") not in (0, 1, 2, 3):
                raise Unusable("the grade of %d is not 0, 1, 2 or 3" % n)
            if s.get("entry") is not None and not (isinstance(s["entry"], int) and s["entry"] in entries):
                raise Unusable("there is no open entry %s" % s["entry"])
            if s.get("with") is not None and not (isinstance(s["with"], int) and 1 <= s["with"] < n):
                raise Unusable("%d: \"with\" must be the number of an earlier candidate" % n)
        return got
    got = ask(client, CHOOSE, "OPEN ENTRIES\n%s\n\nCANDIDATES\n%s" % (
        _opened(entries), "\n".join(_candidate(n, s) for n, s in enumerate(part, 1))), good)
    for n, s in enumerate(part, 1):
        s["grade"], s["entry"] = got[n]["grade"], _entry_for(s, got[n].get("entry"), entries)
        other = got[n].get("with")
        s["with"] = part[other - 1] if other and s["entry"] is None and not s["alone"] else None


def _choose_all(client, part, entries):
    """The stories of a batch that could not be judged. A batch that fails is halved until the one that spoils it
    stands alone; when both halves fail, the fault is not one story's, and the search ends."""
    try:
        _choose(client, part, entries)
        return []
    except (Unusable, urllib.error.HTTPError) as exc:
        lane.log("  live: %d stories not judged at once: %s" % (len(part), str(exc)[:140]))
    while len(part) > 1:
        failed = []
        for half in (part[:len(part) // 2], part[len(part) // 2:]):
            try:
                _choose(client, half, entries)
            except (Unusable, urllib.error.HTTPError):
                failed.append(half)
        if len(failed) != 1:
            return part if failed else []
        part = failed[0]
    return part


def choose(client, stories, entries):
    """Decide each story: sets story["grade"], and story["entry"] or story["with"] when it belongs elsewhere.
    Returns those that could not be judged."""
    parts = [stories[i:i + BATCH] for i in range(0, len(stories), BATCH)]
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        return [s for bad in pool.map(lambda part: _choose_all(client, part, entries), parts) for s in bad]


def settle(client, stories, entries, room):
    """One look at all the stories that matter: joins those that are one story and grades down (to 1) those that
    do not make the day. A 3 always does. Without a usable answer the first look's grades decide."""
    if not stories:
        return
    most = max(1, room)

    def good(answer):
        same, keep = {}, []
        for x in answer.get("same") or ():
            n, other, entry = x.get("n"), x.get("with"), x.get("entry")
            if not all(v is None or isinstance(v, int) for v in (n, other, entry)):
                raise Unusable("the numbers of stories must be whole numbers")
            if n not in range(1, len(stories) + 1):
                raise Unusable("there is no picked story %s" % n)
            if entry is not None and entry not in entries:
                raise Unusable("there is no open entry %s" % entry)
            if entry is None and other not in range(1, n):
                raise Unusable("%d: \"with\" must be the number of an earlier picked story" % n)
            same[n] = (other, entry)
        for n in answer.get("keep") or ():
            if not isinstance(n, int) or n not in range(1, len(stories) + 1):
                raise Unusable("there is no picked story %s" % n)
            if n not in keep and n not in same:
                keep.append(n)
        return same, keep[:most]
    try:
        same, keep = ask(client, SETTLE % most, "OPEN ENTRIES\n%s\n\nPICKED\n%s" % (
            _opened(entries), "\n".join("%s [grade %d]" % (_candidate(n, s), s["grade"]) for n, s in enumerate(stories, 1))), good)
    except (Unusable, urllib.error.HTTPError) as exc:
        lane.log("  live: no second look: %s" % str(exc)[:140])
        same, keep = {}, sorted(range(1, len(stories) + 1), key=lambda n: -stories[n - 1]["grade"])[:most]
    for n, s in enumerate(stories, 1):
        if n in same and s["alone"]:
            continue
        elif n in same:
            other, entry = same[n]
            s["entry"], s["with"] = _entry_for(s, entry, entries), stories[other - 1] if entry is None else None
        elif n not in keep and s["grade"] < 3 and not _wide(s):
            s["grade"] = 1


def _both_big(outlets, others):
    return min(len(outlets), len(others)) >= OWN


def _entry_for(story, entry, entries):
    """The open entry the model put a story into, unless it stands alone or both are big enough to."""
    if entry is None or story["alone"] or _both_big(entries[entry]["outlets"], _domains(story["items"])):
        return None
    return entry


def _wide(story):
    """In many outlets, and not a sports result: those the model judges alone."""
    sports = sum("sports" in (r["topics"] or "").split(",") for r in story["items"])
    return len(_domains(story["items"])) >= WIDE and 2 * sports <= len(story["items"])


def merge(stories):
    """Put a story that belongs with an earlier one into it."""
    kept = []
    for s in stories:
        home = s.get("with")
        while home is not None and home.get("with") is not None:
            home = home["with"]
        if home is None or _both_big(_domains(home["items"]), _domains(s["items"])):
            s["with"] = None
            kept.append(s)
            continue
        home["items"] = sorted(home["items"] + s["items"], key=lambda r: (r["at"], r["id"]))
        home["fresh"] += s["fresh"]
        home["parts"] += s["parts"]
        home["grade"] = max(home["grade"], s["grade"])
    return kept


# --- writing -------------------------------------------------------------------------------

_MENU = re.compile(r"^\d+ min$", re.M)


def clean(text):
    """An article's text without what is not the article: Al Jazeera's list of other stories, the summary RTS has
    an AI write, "read also" lines. A page that is only a menu of other articles (NZZ without a login) is empty."""
    text = re.sub(r"^Recommended Stories$.*?^end of list$\n?", "", text or "", flags=re.M | re.S)
    text = re.sub(r"\A.{0,3000}?Résumé proposé par l.IA[^\n]*\n", "", text, flags=re.S)
    text = re.sub(r"^\W*(?:à |a )?lire aussi.*$\n?", "", text, flags=re.M | re.I)
    return "" if len(_MENU.findall(text)) >= 3 else text


def _pick(items, feeds, reduce=()):
    """The reports to read for one entry, best first: the newest of each outlet, outlets in different languages first."""
    newest = {}
    for r in sorted(items, key=lambda r: r["at"]):
        newest[r["domain"] or r["feed"]] = r
    ranked = sorted(newest.values(), key=lambda r: ((r["domain"] or "") in reduce, r["at"]))
    out, langs = [], set()
    for r in ranked:
        lang = feeds.get(r["feed"], {}).get("lang")
        if lang not in langs:
            langs.add(lang)
            out.append(r)
    return out + [r for r in ranked if r not in out]


def _sources(picked, feeds, first, read):
    """Up to ARTICLES of the reports, numbered from `first`, those with a readable text before the others:
    [(the source as stored, all its words, the source as shown to the model)]."""
    full, bare = [], []
    for r in picked[:ARTICLES + SPARE]:
        if len(full) == ARTICLES:
            break
        try:
            text = clean(read(r["url"])) if r["url"] else ""
        except Exception as exc:              # one page costs that page only
            lane.log("  live: %s not read: %s" % (r["domain"], str(exc)[:80]))
            text = ""
        (full if len(text) >= 400 else bare).append((r, text[:ARTICLE_CHARS] if len(text) >= 400 else ""))
    out = []
    for n, (r, text) in enumerate((full + bare)[:ARTICLES], first):
        out.append((
            {"n": n, "item": r["id"], "domain": r["domain"] or r["feed"], "url": r["url"], "title": r["title"], "at": r["at"],
             "lang": feeds.get(r["feed"], {}).get("lang", "en")},
            "%s\n%s\n%s\n%s" % (r["title"], r["summary"] or "", text, r["domain"]),
            "SOURCE [%d] %s, published %s UTC\nTitle: %s\nSummary: %s\nText: %s" % (
                n, r["domain"], r["at"][:16].replace("T", " "), r["title"], r["summary"] or "",
                text or "(only the summary is available)")))
    return out


def _today(now):
    return "Now: %s UTC\n\n" % now.strftime("%A %d %B %Y, %H:%M")


def _page(r):
    """One article under one address: DW's feeds give the same one with different tails."""
    return (r["domain"], (r["url"] or r["title"]).split("?")[0])


def _without(made, other):
    return "SOURCES\n\n" + "\n\n".join(x for s, _, x in made if s["n"] not in other)


def _parts(story, made, other):
    """The items this entry does not tell: (set apart by the writer, with the whole story they came with when
    nothing of it was used; of a joined story, never read). Both are judged again."""
    seen = {s["item"]: s["n"] in other for s, _, _ in made}
    apart, unread = {i for i, away in seen.items() if away}, set()
    for part in story["parts"]:
        got = [seen[r["id"]] for r in part if r["id"] in seen]
        if all(got):
            (apart if got else unread).update(r["id"] for r in part)
    return apart, unread


def write_first(client, story, feeds, now, read, reduce=()):
    made = _sources(_pick(story["items"], feeds, reduce), feeds, 1, read)
    texts = {s["n"]: said for s, said, _ in made}
    shown = "SOURCES\n\n" + "\n\n".join(x for _, _, x in made)

    def good(answer):
        if "title" in answer and answer["title"] is None:
            return None
        doc = {k: answer.get(k) for k in ("title", "body", "why", "unknown")}
        check(doc, texts, WORDS_FIRST)
        other = _apart(answer, texts)
        return dict(doc, other=sorted(other))
    doc = ask(client, FIRST, _today(now) + shown, good)
    if doc is not None:
        doc = _corrected(client, FIRST, _today(now) + shown, doc, doc, _without(made, doc["other"]), good)
    if doc is None:                          # a page that needs a browser, a bare headline
        return None
    apart, unread = _parts(story, made, doc["other"])
    items = [r for r in story["items"] if r["id"] not in apart | unread]
    kept = [s for s, _, _ in made if s["n"] not in doc["other"]]
    return dict(doc, grade=story["grade"], topics=_topics(items), sources=kept,
                facts=" ".join(sorted(set().union(*(numbers(texts[s["n"]]) for s in kept)))),
                outlets=_domains(items), updates=[], other=(apart, unread))


def write_update(client, entry, story, feeds, now, read, reduce=()):
    """The entry with the new reports taken in, and "none", "minor" or "major"."""
    known = {_page(s) for s in entry["sources"]}
    base = max(s["n"] for s in entry["sources"])
    fresh = [r for r in _pick(story["fresh"], feeds, reduce) if _page(r) not in known]
    new = dict(entry, other=(set(), set()), outlets=list(dict.fromkeys(entry["outlets"] + _domains(story["fresh"]))))
    if not fresh:
        return new, "none"
    made = _sources(fresh, feeds, base + 1, read)
    texts = {s["n"]: said for s, said, _ in made}
    # What the entry already said was checked when it was written: its numbers stand.
    before = "%s %s %s" % (entry["title"], entry["body"], entry.get("facts", ""))
    texts.update({s["n"]: before for s in entry["sources"]})

    def good(answer):
        change = answer.get("change")
        if change not in ("none", "minor", "major"):
            raise Unusable("change must be none, minor or major")
        other = _apart(answer, [s["n"] for s, _, _ in made])
        if change == "none":
            return {"other": sorted(other)}, change
        doc = {k: answer.get(k) for k in ("title", "body", "why", "unknown", "update")}
        if not isinstance(doc["update"], str) or not cited(doc["update"]) & {s["n"] for s, _, _ in made}:
            raise Unusable("the update must cite a new source")
        check(doc, texts, WORDS_UPDATED)
        return dict(doc, other=sorted(other)), change
    old = json.dumps({k: entry.get(k) for k in ("title", "body", "why", "unknown")}, ensure_ascii=False)
    shown = "NEW SOURCES\n\n" + "\n\n".join(x for _, _, x in made)
    question = _today(now) + "ENTRY (first written %s UTC, last changed %s UTC)\n%s\n\n%s" % (
        entry["opened"][:16], entry["moved"][:16], old, shown)
    doc, change = ask(client, UPDATE, question, good)
    if change != "none":
        doc, change = _corrected(client, UPDATE, question, dict(doc, change=change), (doc, change),
                                 "SOURCE [0] the entry before this update, checked then: what it says is sourced\n%s\n\n%s" % (
                                     old, _without(made, doc["other"])), good)
    apart, unread = new["other"] = _parts(story, made, doc["other"])
    new["outlets"] = list(dict.fromkeys(entry["outlets"] + _domains([r for r in story["fresh"] if r["id"] not in apart | unread])))
    made = [x for x in made if x[0]["n"] not in doc["other"]]
    if change == "none":
        return new, change
    new.update({k: doc[k] for k in ("title", "body", "why", "unknown")})
    new["sources"] = entry["sources"] + [s for s, _, _ in made]
    new["facts"] = " ".join(sorted(set(entry.get("facts", "").split()).union(*(numbers(said) for _, said, _ in made))))
    new["updates"] = [{"at": state.iso(now), "text": doc["update"], "major": change == "major"}] \
        + entry["updates"]
    new["grade"] = max(entry["grade"], story.get("grade") or 0)
    return new, change


def _topics(items):
    return list(dict.fromkeys(t for r in items for t in (r["topics"] or "").split(",") if t and t != "sports"))[:3]


# --- one pass ------------------------------------------------------------------------------

def _mark(conn, rows, what, entry, now):
    conn.executemany("INSERT INTO live_items (item, entry, what, tries, at) VALUES (?,?,?,0,?) ON CONFLICT(item)"
                     " DO UPDATE SET entry=excluded.entry, what=excluded.what, at=excluded.at",
                     [(r["id"], entry, what, state.iso(now)) for r in rows])


def _failed(conn, rows, now):
    """One more failed try for these items. After GIVE_UP they are left out, as headlines."""
    for r in rows:
        conn.execute("INSERT INTO live_items (item, entry, what, tries, at) VALUES (?,NULL,'waiting',1,?)"
                     " ON CONFLICT(item) DO UPDATE SET what=CASE what WHEN 'apart' THEN what ELSE 'waiting' END,"
                     " tries=tries+1, at=excluded.at",
                     (r["id"], state.iso(now)))
        conn.execute("UPDATE live_items SET what='left' WHERE item=? AND tries >= ?", (r["id"], GIVE_UP))


def _save(conn, doc, change, now):
    """Store an entry; returns its id. Only a new entry or a major change moves it to the top, and only a change
    of its text keeps it alive."""
    doc, stamp = dict(doc), state.iso(now)
    ident, opened, moved = doc.pop("id", None), doc.pop("opened", stamp), doc.pop("moved", stamp)
    touched = doc.pop("touched", stamp) if change == "none" else stamp
    doc.pop("touched", None)
    if change == "major":
        moved = stamp
    body = json.dumps(doc, ensure_ascii=False)
    if ident is None:
        return conn.execute("INSERT INTO live_entries (opened, moved, touched, doc) VALUES (?,?,?,?)",
                            (opened, moved, touched, body)).lastrowid
    conn.execute("UPDATE live_entries SET moved=?, touched=?, doc=? WHERE id=?", (moved, touched, body, ident))
    return ident


def weights(repo):
    """(never, reduce): the reader's own lists of domains, reader-profile/source-weights.yml. Read line by
    line: its comments hold colons, which the registry's small YAML reader takes for keys."""
    out, key = {"never": [], "reduce": []}, None
    try:
        with open(os.path.join(repo, "reader-profile", "source-weights.yml"), encoding="utf-8") as fh:
            for line in fh:
                line = line.split("#")[0].rstrip()
                if line and not line[0].isspace() and line[0] != "-":
                    key = line.split(":")[0]
                elif line.strip().startswith("- ") and key in out:
                    out[key].append(line.strip()[2:].strip().strip("\"'"))
    except OSError as exc:
        lane.log("  live: source weights not read: %s" % str(exc)[:80])
    return tuple(out["never"]), tuple(out["reduce"])


def step(conn, feeds, now, client, read=desk_sheet.read_article, never=(), reduce=(), became=()):
    """Take in what the lane settled. Returns counts; raises OSError when the service cannot be used, after
    keeping what was finished."""
    client, feeds = _Pass(client), _own(feeds, never)
    conn.executescript(SCHEMA)
    stats = {"new": 0, "major": 0, "minor": 0, "none": 0, "left": 0, "failed": 0}
    stories, entries = gather(conn, feeds, now, became), _entries(conn, now - ALIVE)
    loose = [s for s in stories if s["entry"] is None]
    unjudged = choose(client, loose, entries)
    for s in unjudged:
        _failed(conn, s["fresh"], now)
        stats["failed"] += 1
    ready = merge([s for s in loose if not any(s is u for u in unjudged)])
    for s in ready:
        if _wide(s):
            s["grade"] = max(s["grade"], 2)
    picked = [s for s in ready if s["entry"] is None and s["grade"] >= 2]
    today = conn.execute("SELECT COUNT(*) FROM live_entries WHERE opened >= ?",
                         (state.iso(now - dt.timedelta(hours=24)),)).fetchone()[0]
    settle(client, picked, entries, max(A_PASS, A_DAY - today))
    ready = merge(ready)
    # Several stories for one entry are one update of it.
    homes = {}
    for s in [s for s in stories if s["entry"] is not None and s not in loose] + [s for s in ready if s["entry"] is not None]:
        home = homes.setdefault(s["entry"], dict(s, fresh=[], items=[], parts=[]))
        home["parts"] = home["parts"] + s["parts"]
        home["fresh"] = home["fresh"] + s["fresh"]
        home["items"] = home["items"] + s["items"]
        home["grade"] = max(home.get("grade") or 0, s.get("grade") or 0)
    jobs = list(homes.values())
    for s in ready:
        if s["entry"] is None and s["grade"] >= 2:
            jobs.append(s)
        elif s["entry"] is None:
            _mark(conn, s["fresh"], "left", None, now)
            stats["left"] += len(s["fresh"])
    conn.commit()

    def work(s):
        if s["entry"] is not None:
            return write_update(client, entries[s["entry"]], s, feeds, now, read, reduce)
        doc = write_first(client, s, feeds, now, read, reduce)
        return doc, "new" if doc else "empty"
    down = None
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        running = {pool.submit(work, s): s for s in jobs}
        for f in concurrent.futures.as_completed(running):
            s = running[f]
            try:
                doc, change = f.result()
            except (Unusable, urllib.error.HTTPError) as exc:      # about this one story
                lane.log("  live: not used, %s: %s" % (ascii(s["items"][0]["title"])[:60], str(exc)[:140]))
                _failed(conn, s["fresh"], now)
                stats["failed"] += 1
            except OSError as exc:            # the service: the story waits for the next pass
                down = exc
            else:
                if change == "empty":
                    _mark(conn, s["fresh"], "left", None, now)
                    stats["left"] += len(s["fresh"])
                    continue
                apart, unread = doc.pop("other")
                _mark(conn, [r for r in s["fresh"] if r["id"] in apart], "apart", None, now)
                used = {r["item"] for r in conn.execute("SELECT item FROM live_items WHERE what='used'")}
                rows = s["items"] if change == "new" else [r for r in s["fresh"] + s["items"] if r["id"] not in used]
                rows = [r for r in rows if r["id"] not in apart | unread]
                _mark(conn, rows, "used", _save(conn, doc, change, now), now)
                stats[change] += 1
            conn.commit()
    conn.execute("DELETE FROM live_entries WHERE touched < ?", (state.iso(now - dt.timedelta(days=state.KEEP_DAYS)),))
    conn.commit()
    if isinstance(down, Late) and stats["new"] + stats["major"] + stats["minor"] + stats["none"]:
        lane.log("  live: %s; the rest waits" % down)          # slow, but it moves
    elif down is not None:
        raise down
    return stats


# --- the page ------------------------------------------------------------------------------

def _when(stamp):
    return state.parse(stamp).astimezone(ZONE)


def _day(d):
    return "%s %d %s" % (d.strftime("%A"), d.day, d.strftime("%B"))


def _web(url):
    """The address if it is one a page may link to, else nothing: a feed can give any text as a link."""
    return url if (url or "").startswith(("https://", "http://")) else ""


def _html(text, sources):
    """The text as escaped HTML, each citation a link to the report it names."""
    def link(m):
        out = []
        for n in re.split(r"\s*,\s*", m.group(1)):
            src = sources.get(int(n))
            if src and _web(src["url"]):
                out.append('<a class="cite" href="%s" target="_blank" rel="noopener noreferrer" title="%s">%s</a>' % (
                    html.escape(src["url"]), html.escape("%s: %s" % (src["domain"], src["title"])), n))
        return "".join(out)
    return _CITE.sub(link, html.escape(text or "", quote=False))


def _shown(e):
    """One entry as the page prints it."""
    sources = {s["n"]: s for s in e["sources"]}
    said = [e["body"], e["why"] or "", e["unknown"] or ""] + [u["text"] for u in e["updates"]]
    used = cited(" ".join(said))
    domains = list(dict.fromkeys(s["domain"] for s in e["sources"] if s["n"] in used))
    opened, moved = _when(e["opened"]), _when(e["moved"])
    return {"id": "lv-%d" % e["id"], "title": e["title"], "grade": e["grade"], "topics": e["topics"],
            "moved": e["moved"], "time": moved.strftime("%H:%M"),
            "opened": None if e["moved"] == e["opened"] else
            opened.strftime("%H:%M") if opened.date() == moved.date() else "%s, %s" % (_day(opened), opened.strftime("%H:%M")),
            "body": [_html(para, sources) for para in e["body"].split("\n") if para.strip()],
            "why": _html(e["why"], sources), "unknown": _html(e["unknown"], sources),
            "updates": [{"at": u["at"], "time": _when(u["at"]).strftime("%H:%M"),
                         "day": None if _when(u["at"]).date() == moved.date() else _day(_when(u["at"])),
                         "text": _html(u["text"], sources), "major": u["major"]} for u in e["updates"]],
            "sources": [{"n": s["n"], "domain": s["domain"], "url": _web(s["url"]), "title": s["title"], "lang": s["lang"]}
                        for s in e["sources"] if s["n"] in used],
            "also": [d for d in e["outlets"] if d not in domains]}


def _left(conn, feeds, now, became):
    """The reports of the last day that are in no entry: left out, waiting, or not come to yet. A copy of
    something the page shows, or of another one in the list, is not listed again. Sport is not listed at all."""
    day, what = state.iso(now - dt.timedelta(hours=24)), dict(conn.execute("SELECT item, what FROM live_items").fetchall())
    out = []
    for items, tied in _groups(conn, feeds, now, became):
        if _sport(conn, items, tied):
            continue
        rest = [r for r in items if r["first_seen"] >= day and what.get(r["id"]) != "used"]
        own = [r for r in rest if r["status"] != state.SAME or what.get(r["id"]) == "apart"]
        out += own if own or any(what.get(i) == "used" for i in tied) else rest[:1]
    out.sort(key=lambda r: (r["at"], r["id"]), reverse=True)
    return out[:LEFT_OUT]


def view(conn, feeds, now, never=(), became=()):
    """What the page shows, ready to print: entries by the day they last moved, newest first, those of one
    hour by weight and then by the number of outlets, and the headlines of the last day that were not written up."""
    conn.executescript(SCHEMA)
    entries = sorted(_entries(conn, now - SHOWN).values(), key=lambda e: (e["moved"], e["grade"], len(e["outlets"]), e["id"]),
                     reverse=True)
    days = []
    for e in entries:
        date = _when(e["moved"]).date()
        if not days or days[-1]["date"] != date.isoformat():
            days.append({"date": date.isoformat(), "label": _day(date), "entries": []})
        days[-1]["entries"].append(_shown(e))
    left = [{"title": r["title"], "url": _web(r["url"]), "domain": r["domain"] or r["feed"],
             "lang": feeds.get(r["feed"], {}).get("lang", "en")} for r in _left(conn, _own(feeds, never), now, became)]
    changed = max([e["touched"] for e in entries], default=state.iso(now))
    at = _when(changed)
    return {"built": state.iso(now), "slug": SLUG, "changed": changed,
            "changed_text": "%s, %s" % (_day(at), at.strftime("%H:%M")), "count": len(entries), "days": days, "left_out": left}


# Jekyll reads the file as YAML, which refuses these: one in a headline would stop the whole site's build.
_NOT_YAML = re.compile("[^\\t\\n\\r\\x20-\\x7e\\x85\\xa0-\\ud7ff\\ue000-\\ufefe\\uff00-\\ufffd\\U00010000-\\U0010ffff]")


def _tidy(x):
    if isinstance(x, dict):
        return {k: _tidy(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_tidy(v) for v in x]
    return _NOT_YAML.sub("", x) if isinstance(x, str) else x


def save(conn, feeds, now, path, never=(), became=()):
    """Write the view, unless only its time would change. Returns whether it was written."""
    new = _tidy(view(conn, feeds, now, never, became))
    try:
        with open(path, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        old = {}
    if {k: v for k, v in old.items() if k != "built"} == {k: v for k, v in new.items() if k != "built"}:
        return False
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(new, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    os.replace(path + ".tmp", path)
    return True
