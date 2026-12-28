#!/usr/bin/env python3
"""Compact readers for what tools/fetch.py saves: feed item lists and article text.

Writers used to write a throwaway parser every run (a titles.py and a txt.py in the session
scratchpad, re-invented each time) and read their output whole: every feed item whatever its
date, and article text with the site's menus still in it. In the News run of 2026-11-27 that
was about 60K characters of feed listing and 80K of article text, all of it written to the
cache and re-read on every later turn. These two commands do the same job deterministically:

  feeds.py titles [--hours H | --since ISO] [--max N] FILE...
      One line per feed item: `YYYY-MM-DD HH:MM | title | url`, newest first, items older
      than the window dropped. An item with no parsable date is KEPT and shown as `undated`
      (a feed without dates must not vanish). Known tracking parameters (utm_*, fbclid, ...)
      are dropped from URLs; everything else, fragment included, is kept as written. Reads
      RSS 2.0, Atom, RSS 1.0/RDF (HTML entities such as &nbsp; tolerated), JSON Feed and a
      bare JSON array of posts (WordPress REST). A header line per file gives
      `== NAME: kept/total in window`.

  feeds.py text [--max CHARS] FILE
      The article's readable text: <article>, else <main>, else <body>, without script,
      style, nav, footer, aside, form and menu chrome. An <article> or <main> is read even
      inside a wrapper whose class looks like chrome. When that comes back shorter
      than 400 characters (an unusual layout), it falls back to the whole page's text, so a
      page is never silently emptied. Output is capped at --max (default 6000) with a
      `[... cut at N of M characters]` marker.

Stdlib only; exit 0 even on an unreadable file (it prints why), so a sweep keeps going.
"""
import argparse
import datetime as dt
import email.utils
import html
import html.entities
import html.parser
import json
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET

# Only names that are tracking everywhere. `ref`, `src`, `feed` or `rss` can select the page
# itself (?feed=rss2, ?src=...), so they stay.
_TRACKING = re.compile(r"^(utm_[a-z]+|traffic_source|at_[a-z_]+|cmpid|ns_[a-z]+|ito|xtor|"
                       r"fbclid|gclid|mc_[a-z]+|ocid)$", re.I)


def clean_url(url):
    """Drop known tracking query parameters. Every other byte stays as written: the other
    parameters (even `?12345` with no `=`), their encoding and order, and the fragment (a
    `#/article/99` route is the page)."""
    url = (url or "").strip()
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return url
    if not parts.query:
        return url
    segs = parts.query.split("&")
    kept = [seg for seg in segs
            if seg and not _TRACKING.match(urllib.parse.unquote_plus(seg.split("=", 1)[0]))]
    if kept == segs:
        return url
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "&".join(kept),
                                    parts.fragment))


def parse_date(s):
    """RFC 822 (RSS), ISO 8601 (Atom, JSON Feed, dc:date) -> aware UTC datetime, or None."""
    if not s:
        return None
    s = s.strip()
    try:
        d = email.utils.parsedate_to_datetime(s)
        if d is not None:
            return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError, IndexError):
        pass
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _text(el):
    return re.sub(r"\s+", " ", html.unescape("".join(el.itertext()))).strip() if el is not None else ""


_XML_ENTITIES = {b"amp", b"lt", b"gt", b"quot", b"apos"}


def _html_entities_to_xml(raw):
    """&nbsp; &eacute; ... are HTML, not XML; many feeds use them anyway. Turn each into a
    numeric reference (an unknown name into literal text) so the feed parses."""
    def repl(m):
        name = m.group(1)
        if name in _XML_ENTITIES:
            return m.group(0)
        cp = html.entities.name2codepoint.get(name.decode("ascii"))
        return b"&#%d;" % cp if cp else b"&amp;" + name + b";"
    return re.sub(rb"&([A-Za-z][A-Za-z0-9]*);", repl, raw)


# Where a feed keeps an item's description, best first (`encoded` and `content` hold the article).
_SUMMARY_TAGS = ("description", "summary", "encoded", "content")
_ENTRY_TAGS = _SUMMARY_TAGS + ("title", "guid", "id", "identifier", "announce_type")


def _entries_xml(raw):
    """One dict of raw strings per item: title, link, date, guid, summary, announce."""
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        root = ET.fromstring(_html_entities_to_xml(raw))
    out = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        title = link = date = ""
        extra = {}
        for ch in el:
            name = _local(ch.tag)
            # media:title and media:description caption a picture, not the item.
            if name in _ENTRY_TAGS and "/mrss" not in str(ch.tag):
                extra[name] = extra.get(name) or _text(ch)
            if name == "title":
                title = _text(ch)
            elif name == "link":
                href = ch.get("href")
                rel = ch.get("rel", "alternate")
                if href and rel == "alternate" and not link:
                    link = href
                elif not href and not link:
                    link = _text(ch)
            elif name in ("pubdate", "published", "updated", "date", "issued") and not date:
                date = _text(ch)
            elif name == "guid" and not link and ch.get("isPermaLink", "true") != "false":
                link = _text(ch)
        if title or link:
            out.append({"title": title, "link": link, "date": date, "own_title": extra.get("title") or title,
                        "guid": extra.get("guid") or extra.get("id") or extra.get("identifier") or "",
                        "summary": next((extra[t] for t in _SUMMARY_TAGS if extra.get(t)), ""),
                        "announce": extra.get("announce_type") or ""})
    return out


def _str(v):
    """A JSON field as text: WordPress REST nests it ({"rendered": "..."}) and may put HTML in it."""
    if isinstance(v, dict):
        v = v.get("rendered") or v.get("text") or ""
    if v is None or isinstance(v, (list, dict, bool)):
        return ""
    return html.unescape(re.sub(r"<[^>]+>", "", str(v)))


def _entries_json(raw):
    """JSON Feed ({"items": [...]}) or a bare array of posts (WordPress /wp-json/wp/v2/posts)."""
    data = json.loads(raw)
    items = data if isinstance(data, list) else (data.get("items") if isinstance(data, dict) else None)
    if not isinstance(items, list):
        raise ValueError("no item list")
    out = []
    for it in items:
        if isinstance(it, dict):
            out.append({"title": _str(it.get("title")),
                        "link": _str(it.get("url") or it.get("external_url") or it.get("link")),
                        "date": _str(it.get("date_published") or it.get("date_modified")
                                     or it.get("date_gmt") or it.get("date")),
                        "guid": _str(it.get("id") or it.get("guid")),
                        "summary": _str(it.get("summary") or it.get("content_text")
                                        or it.get("excerpt") or it.get("content_html")
                                        or it.get("content")),
                        "announce": ""})
    return out


def _read_rows(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    head = raw.lstrip()[:1]
    try:
        return _entries_json(raw) if head in (b"{", b"[") else _entries_xml(raw)
    except (ET.ParseError, ValueError) as exc:
        raise ValueError("not a feed (%s)" % str(exc).split("\n")[0][:80])


def read_items(path):
    """[(title, url, aware datetime | None)] from one saved feed file. Raises ValueError."""
    return [(re.sub(r"\s+", " ", r["title"]).strip(), clean_url(r["link"]), parse_date(r["date"]))
            for r in _read_rows(path)]


_ARXIV_LEAD = re.compile(r"^arXiv:\S+\s+Announce Type:\s*(\S+)\s+Abstract:\s*", re.I)


def _plain(s, cap):
    """Text without markup, one line, at most `cap` characters, storable (no lone surrogates)."""
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or "")).encode("utf-8", "replace").decode("utf-8")
    return re.sub(r"\s+", " ", s).strip()[:cap]


_BLOCK_MARKUP = re.compile(r"</?(?:p|br|div|h[1-6]|li|ul|ol|blockquote|tr|table|section)\b[^>]*>", re.I)
# Blocks that say who wrote an item or where it appeared, not what it says.
_NOT_CONTENT = re.compile(
    r"^(?:(?-i:by)|authors?(?:\(s\))?:)\s.{0,3000}$"                       # PLOS ("by A, B"), APS ("Author(s): A")
    r"|^.{0,120}\bVolume \d+, Issue \d+\b.{0,60}$"                         # PNAS, Science: a citation
    r"|^.{0,80}\bPublished online: .{0,120}$"                               # Nature
    r"|^The post .{0,400} appeared first on .{0,120}$", re.I | re.S)       # WordPress
_LEAD_IN = re.compile(
    r"^[^.]{2,80}\set al\.?\s\d{4}\s[A-Za-z&]+\s\d+\s[A-Z]?\d+\s+")         # AAS Nova: "X et al 2026 ApJL 1011 L36"


def _content(s, title, cap):
    """An item's description without its byline, citation or a repeat of its title. A feed that
    offers nothing else has no description: the same words on every item would make them look alike."""
    blocks = [_plain(b, cap) for b in _BLOCK_MARKUP.split(s)]
    keep = [b for b in blocks if b and not _NOT_CONTENT.match(b) and b.lower() != title.lower()]
    return _LEAD_IN.sub("", " ".join(keep))[:cap].strip()


def _utc(d):
    """The date in UTC, or None when it has none: .NET's 0001-01-01 with an offset, for one."""
    try:
        return d.astimezone(dt.timezone.utc) if d else None
    except (OverflowError, ValueError):
        return None


def read_entries(path, summary_max=2000):
    """What read_items gives plus the fields the local lane needs, as dicts: title, url, date,
    guid, summary (plain text), announce (arXiv: new, cross, replace, replace-cross).

    Reads one more date shape than read_items: science.org writes `2026-12-24 T02:00:00 Z`."""
    out = []
    for r in _read_rows(path):
        lead, title = _ARXIV_LEAD.match(r["summary"]), _plain(r.get("own_title") or r["title"], 400)
        out.append({"title": title,
                    "url": _plain(clean_url(r["link"]), 2000),
                    "date": _utc(parse_date(r["date"]) or parse_date(re.sub(r"\s+(?=[TZ])", "", r["date"]))),
                    "guid": _plain(r["guid"], 500),
                    "summary": _content(r["summary"][lead.end():] if lead else r["summary"], title, summary_max),
                    "announce": (r["announce"] or (lead.group(1) if lead else "")).lower()})
    return out


def cmd_titles(a):
    now = dt.datetime.now(dt.timezone.utc)
    since = parse_date(a.since) if a.since else (now - dt.timedelta(hours=a.hours) if a.hours else None)
    for path in a.files:
        name = os.path.splitext(os.path.basename(path))[0]
        try:
            items = read_items(path)
        except Exception as exc:  # one odd file must not end the sweep over the rest
            print("== %s: unreadable -- %s" % (name, str(exc).split("\n")[0][:120]))
            continue
        kept = [i for i in items if i[2] is None or since is None or i[2] >= since]
        kept.sort(key=lambda i: i[2] or now, reverse=True)
        shown = kept[: a.max] if a.max else kept
        extra = "" if len(shown) == len(kept) else ", showing %d" % len(shown)
        print("== %s: %d/%d in window%s" % (name, len(kept), len(items), extra))
        for title, url, d in shown:
            when = d.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M") if d else "undated"
            print("%s | %s | %s" % (when, title or "(no title)", url))
    return 0


_SKIP = {"script", "style", "noscript", "nav", "footer", "aside", "form", "svg",
         "button", "select", "template", "iframe", "figure"}
_BLOCK = {"p", "div", "section", "article", "main", "li", "h1", "h2", "h3", "h4", "h5", "h6",
          "blockquote", "tr", "br", "dd", "dt", "pre", "figcaption", "td"}
# A <header> is kept: inside an article it holds the headline. Site chrome is caught by its
# class / id / ARIA role instead (role=navigation, banner, contentinfo, complementary).
_CHROME = re.compile(r"(^|[\s_-])(menu|nav|navigation|cookie|consent|banner|share|social|related|"
                     r"newsletter|subscribe|breadcrumb|footer|sidebar|promo|advert|paywall|"
                     r"contentinfo|complementary)([\s_-]|$)", re.I)
# Class tokens that describe the CONTENT or the layout, not a chrome block: WordPress puts
# tag-<slug> / category-<slug> on the article and body (tag-social-media), themes put
# no-sidebar / has-sidebar on the page wrapper.
_NOT_CHROME = re.compile(r"^(tag|category|no|not|without|has|is|with)[-_]", re.I)
# Never skipped for a class or id: they ARE the regions (the article's own classes are
# taxonomy), and an <article> or <main> inside a chrome-looking wrapper is still read.
_STRUCTURAL = {"html", "body", "main", "article"}
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source",
         "track", "wbr"}


def _looks_like_chrome(attrs):
    tokens = [t for key in ("class", "id") for t in (attrs.get(key) or "").split()
              if not _NOT_CHROME.match(t)]
    if attrs.get("role"):
        tokens.append(attrs["role"])
    return any(_CHROME.search(t) for t in tokens)


class _Extract(html.parser.HTMLParser):
    """Collects text per region (article / main / body), skipping chrome subtrees.

    Each open element carries a skip state: None (read), "tag" (script, nav, aside, hidden...:
    skipped with everything inside), or "class" (a chrome-looking class or id: skipped, except
    that an <article> or <main> inside it is read)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []     # (tag, skip state, region it opened or None)
        self.regions = {"article": [], "main": [], "body": []}
        self.open = {"article": 0, "main": 0, "body": 0}

    def _skip(self):
        return self.stack[-1][1] if self.stack else None

    def handle_starttag(self, tag, attrs):
        if tag in _VOID:
            if tag == "br" and self._skip() is None:
                self._emit("\n")
            return
        attrs = dict(attrs)
        parent = self._skip()
        if parent == "tag" or tag in _SKIP or attrs.get("aria-hidden") == "true" or "hidden" in attrs:
            state = "tag"
        elif tag in _STRUCTURAL:
            state = None
        elif parent == "class" or _looks_like_chrome(attrs):
            state = "class"
        else:
            state = None
        region = tag if state is None and tag in self.open else None
        self.stack.append((tag, state, region))
        if region:
            self.open[region] += 1
        if state is None and tag in _BLOCK:
            self._emit("\n")

    def handle_endtag(self, tag):
        if tag in _VOID or all(t != tag for t, _, _ in self.stack):
            return
        while self.stack:  # close up to the matching tag (tolerates unclosed children)
            t, state, region = self.stack.pop()
            if state is None and t in _BLOCK:
                self._emit("\n")
            if region:
                self.open[region] -= 1
            if t == tag:
                break

    def handle_data(self, data):
        if self._skip() is None:
            self._emit(data)

    def _emit(self, s):
        for region in ("article", "main", "body"):
            if self.open[region]:
                self.regions[region].append(s)


def _tidy(parts):
    text = "".join(parts)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", l).strip() for l in text.split("\n")]
    return "\n".join(l for l in lines if l)


def extract_text(raw_html, article_only=False):
    """Readable text of a page: article > main > body, chrome removed; falls back to the whole
    body text (chrome included) when the cleaned region is under 400 characters. With
    `article_only` it gives '' then, for a caller that cannot tell menus from an article."""
    p = _Extract()
    try:
        p.feed(raw_html)
        p.close()
    except Exception:  # html.parser is lenient; anything it still rejects falls through
        pass
    for region in ("article", "main", "body"):
        t = _tidy(p.regions[region])
        if len(t) >= 400:
            return t
    if article_only:
        return ""
    plain = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", raw_html)
    plain = html.unescape(re.sub(r"(?s)<[^>]+>", "\n", plain))
    return _tidy([plain])


def cmd_text(a):
    try:
        with open(a.file, encoding="utf-8", errors="replace") as fh:
            raw = fh.read()
    except OSError as exc:
        print("unreadable: %s" % exc)
        return 0
    t = extract_text(raw, a.article_only)
    if a.max and len(t) > a.max:
        t = t[: a.max].rstrip() + "\n[... cut at %d of %d characters]" % (a.max, len(t))
    print(t)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("titles", help="feed items in the window, newest first")
    t.add_argument("--hours", type=float, help="keep items from the last H hours")
    t.add_argument("--since", help="keep items at or after this ISO time")
    t.add_argument("--max", type=int, default=0, help="at most N items per feed (0 = all)")
    t.add_argument("files", nargs="+")
    x = sub.add_parser("text", help="an article's readable text")
    x.add_argument("--max", type=int, default=6000)
    x.add_argument("--article-only", action="store_true", help="nothing rather than a page without a readable body")
    x.add_argument("file")
    a = ap.parse_args(argv)
    return cmd_titles(a) if a.cmd == "titles" else cmd_text(a)


if __name__ == "__main__":
    sys.exit(main())
