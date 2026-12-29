"""The hosted models of the lane: OpenRouter, so the Mac's own stay free during the day.

    question    qwen/qwen4-35b-a3b        the family of the Mac's resident; several hosts serve it
    similarity  qwen/qwen3-embedding-4b   the model embed.py runs, at full precision
    writing     mistralai/mistral-5-flash the live feed (live.py); the owner's choice, 2026-12-29

Client.chat(body) takes the body judge.py and topics.py build for the local model and returns the same
answer shape. Client.embed(rows) has the contract of lane.run_embedder. What a caller sees on failure:
Down (an OSError) when the service, the account or the budget is the reason, and urllib's HTTPError
when it is about this one request. The lane keeps the item for later on the first, not on the second.

The key is read at run time from opencode's own file and is never logged. Every answer states its cost;
`usd` adds them up, and nothing is sent once the month's total reaches MONTH_CAP.
"""
import array
import json
import math
import os
import ssl
import struct
import threading
import time
import urllib.error
import urllib.request

import embed as embedder

URL = "https://openrouter.ai/api/v1/"
KEY_FILE = os.path.expanduser("~/.local/share/opencode/auth.json")
CHAT_MODEL = "qwen/qwen4-35b-a3b"
EMBED_MODEL = "qwen/qwen3-embedding-4b"
WRITE_MODEL = "mistralai/mistral-5-flash"
VECTOR_MODEL = "openrouter:" + EMBED_MODEL
COMPARE_MIN = 0.60       # keeps the pairs the Mac's copy keeps at 0.62 (plan, 4.7)
MONTH_CAP = 15.0         # US dollars; Rafael's figure, 2026-12-29
BATCH = 64
TIMEOUT = 90
WAITS = (3, 10, 25)      # before each retry of a busy service
PATIENCE = 100           # seconds after which a failing request is not tried again
CHAT = "chat/completions"
PING = {"model": CHAT_MODEL, "max_tokens": 16, "reasoning": {"enabled": False},
        "messages": [{"role": "user", "content": "Reply with OK."}]}
CA_FILE = "/etc/ssl/cert.pem"    # the owner's shell exports a bundle that breaks HTTPS


class Down(OSError):
    """The service cannot be used now, whatever is asked."""


def read_key(path=KEY_FILE):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)["openrouter"]["key"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise Down("no OpenRouter key: %s" % type(exc).__name__) from None


def _send(path, body, key):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(), headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "rss-lane/1.0"})
    ctx = ssl.create_default_context(cafile=CA_FILE if os.path.exists(CA_FILE) else None)
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as resp:
        return json.load(resp)


class Client:
    def __init__(self, month_usd=0.0, send=_send, key=read_key, sleep=time.sleep, clock=time.monotonic):
        self.month_usd, self.usd, self.calls = month_usd, 0.0, 0
        self._send, self._key, self._sleep, self._clock = send, key, sleep, clock
        self.why = None          # why the last request failed, None after a good one
        self._count = threading.Lock()      # live.py writes several entries at a time

    def _down(self, why):
        self.why = why
        return Down(why)

    def _once(self, path, body, key):
        """(the answer or None, the HTTP code of a refusal or None, why there is no answer)"""
        try:
            got = self._send(path, dict(body, usage={"include": True}), key)
            with self._count:
                self.calls += 1
                self.usd += float((got.get("usage") or {}).get("cost") or 0)
            error = got.get("error")
        except urllib.error.HTTPError as exc:
            return None, exc.code, "HTTP %d" % exc.code
        except Exception as exc:            # no answer, or one cut off
            return None, None, "%s: %s" % (type(exc).__name__, str(exc)[:100])
        if not error:
            return got, None, None
        code = error.get("code") if isinstance(error, dict) else None     # some hosts fail inside a 200
        return None, code if isinstance(code, int) else None, "error %s in the answer" % code

    def _call(self, path, body, good):
        if self.month_usd + self.usd >= MONTH_CAP:
            raise self._down("the month's budget of $%.0f is spent" % MONTH_CAP)
        try:
            key = self._key()
        except Down as exc:
            raise self._down(str(exc)) from None
        began, chat = self._clock(), path == CHAT
        for wait in WAITS + (None,):
            got, code, why = self._once(path, body, key)
            if got is not None and good(got):
                self.why = None
                return got
            why = why or "an answer without content"
            if code in (401, 402):
                raise self._down("OpenRouter refused the account: HTTP %d" % code)
            if code is not None and code not in (404, 408, 429) and code < 500:
                break
            if wait is None or self._clock() - began > PATIENCE:
                break
            self._sleep(wait)
        # Is it the service, or this request? A plain question tells. If that works, one last try.
        if chat and self._once(CHAT, PING, key)[0] is not None:
            got, _, again = self._once(path, body, key)
            if got is not None and good(got):
                self.why = None
                return got
            raise urllib.error.HTTPError(URL + path, 422, "only this request fails: %s" % (again or why), None, None)
        if code == 403:
            raise self._down("OpenRouter refused the account: HTTP 403")
        raise self._down("OpenRouter is not answering: %s" % why)

    def chat(self, body):
        body = dict(body, model=CHAT_MODEL)
        if (body.pop("chat_template_kwargs", None) or {}).get("enable_thinking") is False:
            body["reasoning"] = {"enabled": False}
        return self._call(CHAT, body, lambda got: bool(got.get("choices")))

    def write(self, body):
        return self._call(CHAT, dict(body, model=WRITE_MODEL), lambda got: bool(got.get("choices")))

    def embed(self, rows):
        """{ref: float16 bytes, unit length} for [(ref, text)]."""
        out = {}
        for start in range(0, len(rows), BATCH):
            part = rows[start:start + BATCH]

            def whole(got, n=len(part)):
                return sorted(d["index"] for d in got.get("data") or ()) == list(range(n)) \
                    and all(len(d["embedding"]) == embedder.DIM for d in got["data"])
            got = self._call("embeddings", {"model": EMBED_MODEL, "encoding_format": "float",
                                            "input": [embedder.INSTRUCTION + t for _, t in part]}, whole)
            for d in got["data"]:
                vec = array.array("d", d["embedding"])
                size = math.sqrt(math.sumprod(vec, vec))
                if not (size > 0 and math.isfinite(size)):
                    raise self._down("a vector that is not usable")
                out[part[d["index"]][0]] = struct.pack("<%de" % len(vec), *(x / size for x in vec))
        return out

    def ready(self):
        """(True, None) until a request fails for a reason that is not the request's own."""
        return self.why is None, self.why

    def probe(self):
        """Ask each model for one thing: whether this tick can use them both."""
        try:
            self.embed([("probe", "probe")])
            self.chat(PING)
        except OSError as exc:
            self.why = self.why or str(exc)[:120]
        return self.ready()
