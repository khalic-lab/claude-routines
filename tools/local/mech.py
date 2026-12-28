"""Stage 1 of the lane: what plain code can settle about an item. No model, no network.

An item leaves this stage as `same` (an identity key it shares with an earlier item), as `stale`
(already old when first seen) or still open, for the embedding stage.

Identity keys:
    url:<canonical URL>   dedup.canon_url, only with a path (a bare host names no story)
    arxiv:<id>, doi:<id>  the paper the item IS, not a paper it mentions (see doc_ids)
    title:<words>         only titles of 6+ words, and only within 48 hours, because feeds repeat
                          titles such as "World News in Brief" for different stories
"""
import datetime as dt
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "dedup"))
import dedup  # noqa: E402

TITLE_WORDS_MIN = 6
TITLE_WINDOW = dt.timedelta(hours=48)

_DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>&?#]+", re.I)
_DOI_TAIL = re.compile(r"(/(pdf|epdf|meta|full|abstract))?[.,;:)\]]*$", re.I)
_NATURE = re.compile(r"nature\.com/articles/([a-z]?\d[\w-]+)", re.I)


def _ids(text):
    out = {"arxiv:" + a for a in dedup.arxiv_ids(text)}
    out |= {"doi:" + _DOI_TAIL.sub("", m.group(0)).lower() for m in _DOI.finditer(text or "")}
    out |= {"doi:10.1038/" + m.group(1).lower() for m in _NATURE.finditer(text or "")}
    return out


def doc_ids(title, summary, url, guid=""):
    """The arXiv id or DOI of the document an item is about, as a set (normally one id).

    An id in the link, the GUID or the title names the item itself. An id in the description
    counts only when it is the only one: a text that names two papers is about neither for sure,
    and a shared key settles `same` with no second look."""
    own = _ids(url) | _ids(guid) | _ids(title)
    if own:
        return own
    cited = _ids(summary)
    return cited if len(cited) == 1 else set()


def title_key(title):
    words = re.sub(r"[\W_]+", " ", (title or "").lower()).split()
    return "title:" + " ".join(words) if len(words) >= TITLE_WORDS_MIN else None


def identity_keys(title, summary, url, guid=""):
    keys = doc_ids(title, summary, url, guid)
    cu = dedup.canon_url(url)
    if cu and "/" in cu:
        keys.add("url:" + cu)
    tk = title_key(title)
    if tk:
        keys.add(tk)
    return keys


def seen_keys(entry, host):
    """What makes a feed entry the one already handled: its URL (whatever feed shows it) or its
    GUID (unique only inside one site). The title only when it has neither."""
    keys = []
    cu = dedup.canon_url(entry["url"])
    if cu and "/" in cu:
        keys.append("u:" + cu)
    if entry["guid"]:
        keys.append("g:%s:%s" % (host, entry["guid"]))
    return keys or ["t:%s:%s" % (host, entry["title"].lower())]


def distinct_documents(ids_a, ids_b):
    """Both name a document and it is not the same one. Two papers are never one event, however
    close their titles, so such a pair is not worth a comparison."""
    return bool(ids_a) and bool(ids_b) and not (ids_a & ids_b)


def is_replacement(entry):
    """arXiv lists new versions of old papers next to new papers."""
    return entry["announce"].startswith("replace")


def match(keys, at, earlier):
    """The earlier item an item is identical to: (ref, key), or None.

    `earlier` maps a key to [(ref, aware datetime)], oldest first."""
    for prefix in ("url:", "arxiv:", "doi:", "title:"):
        for key in sorted(k for k in keys if k.startswith(prefix)):
            for ref, when in earlier.get(key, ()):
                if prefix != "title:" or abs(at - when) <= TITLE_WINDOW:
                    return ref, key
    return None
