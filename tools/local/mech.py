"""Stage 1 of the lane: what plain code can settle about an item. No model, no network.

An identity key two items share either settles the pair or nominates it for the model:

    settles     url:<canonical URL>       only with a path (a bare host names no story)
                arxiv:<id>, doi:<id>      the paper the item IS: the id in its link or GUID
    nominates   about:<id>                a paper it cites, or is
                title:<words>             6+ words, within 48 hours

A wrong `same` loses a story and nothing after this stage would notice, so weak evidence only
nominates: "Comment on arXiv:X" is not X, and two earthquakes can have the same title.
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
_TRACKING_FRAGMENT = re.compile(r"^(xtor|ftag|ref|utm_\w+|at_\w+)=", re.I)
_NATURE = re.compile(r"nature\.com/articles/([a-z]?\d[\w-]+)", re.I)


def _ids(text):
    out = {"arxiv:" + a for a in dedup.arxiv_ids(text)}
    out |= {"doi:" + _DOI_TAIL.sub("", m.group(0)).lower() for m in _DOI.finditer(text or "")}
    out |= {"doi:10.1038/" + m.group(1).lower() for m in _NATURE.finditer(text or "")}
    return out


def own_ids(url, guid=""):
    """The arXiv id or DOI in an item's link or GUID: the document it is."""
    return _ids(url) | _ids(guid)


def doc_ids(title, summary, url, guid=""):
    """The document an item is about: its own id, else the one it cites. An item that cites two is
    about neither for sure."""
    own = own_ids(url, guid)
    if own:
        return own
    cited = _ids(title) | _ids(summary)
    return cited if len(cited) == 1 else set()


def title_key(title):
    words = re.sub(r"[\W_]+", " ", (title or "").lower()).split()
    return "title:" + " ".join(words) if len(words) >= TITLE_WORDS_MIN else None


def url_key(url):
    """dedup.canon_url plus the fragment: a page of notices links each one as page#id. A tracking
    fragment is dropped."""
    cu = dedup.canon_url(url)
    if not cu or "/" not in cu:
        return None
    fragment = url.strip().partition("#")[2]
    return cu + "#" + fragment if fragment and not _TRACKING_FRAGMENT.match(fragment) else cu


def identity_keys(title, summary, url, guid=""):
    keys = own_ids(url, guid) | {"about:" + i for i in doc_ids(title, summary, url, guid)}
    uk = url_key(url)
    if uk:
        keys.add("url:" + uk)
    tk = title_key(title)
    if tk:
        keys.add(tk)
    return keys


def title_seen_key(entry, host):
    return "t:%s:%s" % (host, entry["title"].lower())


def seen_keys(entry, host):
    """What makes a feed entry the one already handled: its URL (whatever feed shows it) or its
    GUID (unique only inside one site). The title only when it has neither."""
    keys = []
    uk = url_key(entry["url"])
    if uk:
        keys.append("u:" + uk)
    if entry["guid"]:
        keys.append("g:%s:%s" % (host, entry["guid"]))
    return keys or [title_seen_key(entry, host)]


def distinct_documents(ids_a, ids_b):
    """Both name a document and it is not the same one. Two papers are never one event, however
    close their titles, so such a pair is not worth a comparison."""
    return bool(ids_a) and bool(ids_b) and not (ids_a & ids_b)


def is_replacement(entry):
    """arXiv lists new versions of old papers next to new papers."""
    return entry["announce"].startswith("replace")


def match(keys, at, earlier, skip=lambda ref: False):
    """What identity keys say about an item: (settled, nominated).

    settled is (ref, key) of the earlier item it is identical to, or None; nominated is the refs
    the model should compare it with whatever their cosine. `earlier` maps a key to
    [(ref, aware datetime, is_stale)], oldest first. A stale item was never news, so sharing its
    paper only nominates."""
    settled, nominated = None, []
    for key in sorted(keys, key=lambda k: (not k.startswith("url:"), k)):
        for ref, when, stale in earlier.get(key, ()):
            if skip(ref):
                continue
            strong = key.startswith("url:") or (key.startswith(("arxiv:", "doi:")) and not stale)
            if strong and settled is None:
                settled = (ref, key)
            elif not strong and (not key.startswith("title:") or abs(at - when) <= TITLE_WINDOW):
                if ref not in nominated:
                    nominated.append(ref)
    return settled, nominated
