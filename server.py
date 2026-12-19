"""Local server for the vocabulary site, with an Unsplash photo for every word.

    python server.py            # then open http://127.0.0.1:8000

The Unsplash Access Key is read from .env and used only here, on the server.
The browser never sees it: it asks this server, which asks Unsplash.

  GET  /api/photos?word=agenda   -> photo candidates for a word (cached in cache/unsplash.json)
  POST /api/track  {word, id}    -> tells Unsplash a photo was chosen (download_location)

Only index.html and audio/*.mp3 are served as files, so .env, cache/ and this
script can never be downloaded.
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE_FILE = ROOT / "cache" / "unsplash.json"

# Every word gets a photo; this is what to search Unsplash for.
PHOTO_WORDS = {
    # 회의
    "agenda": "meeting agenda",
    "minutes": "taking meeting notes",
    "attendee": "conference attendees",
    "postpone": "calendar schedule change",
    "adjourn": "meeting ending handshake",
    "consensus": "team agreement meeting",
    "brainstorm": "team brainstorming whiteboard",
    "action item": "to do checklist",
    "wrap up": "closing laptop office",
    "follow up": "business phone call",
    # 이메일
    "attach": "email attachment laptop",
    "regarding": "writing email laptop",
    "clarify": "explaining at whiteboard",
    "acknowledge": "receiving document office",
    "forward": "sending email",
    "inquiry": "customer service headset",
    "prompt": "stopwatch speed",
    "confirm": "check mark confirmation",
    "notify": "smartphone notification",
    "reschedule": "calendar planner",
    # 재무
    "budget": "budget planning",
    "revenue": "revenue growth chart",
    "profit": "profit money",
    "expense": "expense receipts",
    "invoice": "invoice paperwork",
    "forecast": "financial forecast chart",
    "quarter": "quarterly business report",
    "margin": "calculator finance",
    "reimburse": "receipt reimbursement",
    "audit": "financial audit documents",
    # 프로젝트
    "deadline": "deadline calendar",
    "milestone": "milestone road",
    "deliverable": "project report document",
    "allocate": "team resource planning",
    "prioritize": "priority sticky notes",
    "stakeholder": "business stakeholders meeting",
    "implement": "team working on plan",
    "feasible": "feasibility study",
    "scope": "project plan blueprint",
    "bottleneck": "traffic jam",
    # 협상·계약
    "negotiate": "business negotiation",
    "proposal": "business proposal presentation",
    "contract": "signing contract",
    "terms": "reading contract terms",
    "leverage": "lever balance",
    "compromise": "business discussion compromise",
    "quote": "price quote calculator",
    "renewal": "contract renewal",
    "clause": "legal document",
    "sign off": "signing approval document",
}
# Default photo per word, picked by hand from that word's cached search results
# (ids from cache/unsplash.json). A word not listed, or whose id is gone, uses its first unused result.
PREFERRED = {
    "agenda": "GWe0dlVD9e0", "minutes": "uwpo02K55zw", "attendee": "EVgsAbL51Rk",
    "postpone": "bwOAixLG0uc", "adjourn": "gdCwuKCuJWY", "consensus": "KdeqA3aTnBY",
    "brainstorm": "26MJGnCM0Wc", "action item": "fXlL5I0IvK0", "wrap up": "rtD_lcsN6_U",
    "follow up": "WEDDt-u3q3o", "attach": "kUqqaRjJuw0", "regarding": "Hcfwew744z4",
    "clarify": "5Q07sS54D0Q", "acknowledge": "MhqUBTxQ3Hw", "forward": "HyyHIYz_l0A",
    "inquiry": "wnpf3Q5pkXA", "prompt": "VwqMTcsb0Tg", "confirm": "gzC-fUpvUGY",
    "notify": "mw6Onwg4frY", "reschedule": "FoKO4DpXamQ", "budget": "5AmcgCr8N1Y",
    "revenue": "PcDGGex9-jA", "profit": "DyYbAk1LFEs", "expense": "aYpgA8Lk1TQ",
    "invoice": "spScdgWY-_c", "forecast": "Wb63zqJ5gnE", "quarter": "q21XvpB7uQU",
    "margin": "JhevWHCbVyw", "reimburse": "dtkbdE4YKj8", "audit": "XN4T2PVUUgk",
    "deadline": "jOeh3Lv88xA", "milestone": "2LxJQfP40-o", "deliverable": "6fIxFaOvwHQ",
    "allocate": "wD1LRb9OeEo", "prioritize": "ETRPjvb0KM0", "stakeholder": "ZT5v0puBjZI",
    "implement": "gbzcMKTGHqc", "feasible": "6EnTPvPPL6I", "scope": "URnyBZCnlIs",
    "bottleneck": "Xbh_OGLRfUM", "negotiate": "n95VMLxqM2I", "proposal": "Nd7SpexkoNA",
    "contract": "Mqc-m8kgxkg", "terms": "alCuJsHfOgc", "leverage": "p8JbzOUwdjg",
    "compromise": "_XeQ8XEWb4Q", "quote": "Vs6ip7fsld8", "renewal": "wB9iWZKwljw",
    "clause": "6sl88x150Xs", "sign off": "wNxbeoNUg_4",
}
PER_PAGE = 6
LIMIT_COOLDOWN = 15 * 60  # after a rate-limit answer, don't call Unsplash for this long
ERROR_COOLDOWN = 5 * 60   # after a failed search, don't retry that word for this long


def load_env():
    env = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return {**env, **{k: v for k, v in os.environ.items() if k.startswith("UNSPLASH_") or k == "PORT"}}


ENV = load_env()
KEY = ENV.get("UNSPLASH_ACCESS_KEY", "")
APP = ENV.get("UNSPLASH_APP_NAME", "") or "word_study"
API = ENV.get("UNSPLASH_API_BASE", "https://api.unsplash.com")  # override only for tests
UTM = "utm_source=" + urllib.parse.quote(APP) + "&utm_medium=referral"

cache_lock = threading.Lock()
word_locks = {w: threading.Lock() for w in PHOTO_WORDS}
limited_until = 0.0
failed_until = {}  # word -> time


def read_cache():
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_cache(data):
    CACHE_FILE.parent.mkdir(exist_ok=True)
    tmp = CACHE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(CACHE_FILE)


def with_utm(url):
    return url + ("&" if "?" in url else "?") + UTM


def unsplash(url):
    """GET an Unsplash API URL with the key. Returns (status, json or None, headers)."""
    req = urllib.request.Request(url, headers={"Authorization": "Client-ID " + KEY, "Accept-Version": "v1"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8")), r.headers
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        return e.code, body, e.headers


def is_rate_limited(status, body, headers):
    return status == 429 or (status == 403 and (
        "rate limit" in str(body).lower() or (headers and headers.get("X-Ratelimit-Remaining") == "0")))


def search(word):
    """Photo candidates for a word: from the cache, or one Unsplash search that is then cached."""
    global limited_until
    with cache_lock:
        hit = read_cache().get(word)
    if hit:
        return hit
    if not KEY:
        return {"status": "nokey"}
    with word_locks[word]:  # two tabs asking at once still make one search
        with cache_lock:
            hit = read_cache().get(word)
        if hit:
            return hit
        now = time.time()
        if now < limited_until:
            return {"status": "limited"}
        if now < failed_until.get(word, 0):
            return {"status": "error"}
        q = urllib.parse.urlencode({"query": PHOTO_WORDS[word], "per_page": PER_PAGE,
                                    "orientation": "landscape", "content_filter": "high"})
        try:
            status, body, headers = unsplash(f"{API}/search/photos?{q}")
        except (OSError, ValueError) as e:
            print(f"[unsplash] {word}: {e}")
            failed_until[word] = now + ERROR_COOLDOWN
            return {"status": "error"}
        if is_rate_limited(status, body, headers):
            limited_until = now + LIMIT_COOLDOWN
            print(f"[unsplash] rate limited, pausing searches for {LIMIT_COOLDOWN // 60} min")
            return {"status": "limited"}
        if status != 200 or not isinstance(body, dict):
            print(f"[unsplash] {word}: HTTP {status} {str(body)[:200]}")
            failed_until[word] = now + ERROR_COOLDOWN
            return {"status": "error"}
        photos = [{
            "id": p["id"],
            "alt": p.get("alt_description") or p.get("description") or "",
            "small": p["urls"]["small"],          # hotlinked as returned by the API
            "thumb": p["urls"]["thumb"],
            "color": p.get("color") or "",
            "name": p["user"]["name"],
            "profile": with_utm(p["user"]["links"]["html"]),
            "download_location": p["links"]["download_location"],
        } for p in body.get("results", [])]
        entry = {"status": "ok" if photos else "empty", "photos": photos,
                 "query": PHOTO_WORDS[word], "fetched": int(now)}
        with cache_lock:
            data = read_cache()
            data[word] = entry
            write_cache(data)
        return entry


def track(word, photo_id):
    """The user chose this photo: hit its download_location, as the Unsplash guidelines require."""
    with cache_lock:
        entry = read_cache().get(word) or {}
    photo = next((p for p in entry.get("photos", []) if p["id"] == photo_id), None)
    if not photo:
        return 404, {"status": "unknown"}
    if not KEY:
        return 503, {"status": "nokey"}
    # Only URLs that came from the Unsplash API (and are in our cache) are ever requested.
    try:
        status, _, _ = unsplash(photo["download_location"])
    except (OSError, ValueError) as e:
        print(f"[unsplash] track {photo_id}: {e}")
        return 502, {"status": "error"}
    return (200, {"status": "ok"}) if status == 200 else (502, {"status": "error", "http": status})


def default_first(word, entry):
    """Put first the hand-picked photo (PREFERRED), or else one no earlier word already shows by default."""
    photos = entry.get("photos") or []
    with cache_lock:
        data = read_cache()
    used = set()
    for w in PHOTO_WORDS:
        cand = (data.get(w) or {}).get("photos") or []
        if w == word:
            cand = photos
        pick = next((p for p in cand if p["id"] == PREFERRED.get(w) and p["id"] not in used), None) \
            or next((p for p in cand if p["id"] not in used), None)
        if w == word:
            return ([pick] + [p for p in photos if p is not pick]) if pick else photos
        if pick:
            used.add(pick["id"])
    return photos


def public(entry, word):
    """What the browser gets: no download_location, credit links ready to use."""
    out = {k: v for k, v in entry.items() if k != "photos"}
    if "photos" in entry:
        out["photos"] = [{k: v for k, v in p.items() if k != "download_location"}
                         for p in default_first(word, entry)]
        out["unsplash"] = with_utm("https://unsplash.com/")
    return out


FILES = {"/": "index.html", "/index.html": "index.html"}
TYPES = {".html": "text/html; charset=utf-8", ".mp3": "audio/mpeg"}


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json; charset=utf-8", cache="no-store"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/api/photos":
            word = urllib.parse.parse_qs(url.query).get("word", [""])[0]
            if word not in PHOTO_WORDS:
                return self.send(404, {"status": "off"})
            return self.send(200, public(search(word), word))
        name = FILES.get(url.path)
        if not name and re.fullmatch(r"/audio/[a-z0-9-]+(_ex)?\.mp3", url.path):
            name = url.path[1:]
        f = ROOT / name if name else None
        if not f or not f.is_file():
            return self.send(404, b"Not found", "text/plain; charset=utf-8")
        self.send(200, f.read_bytes(), TYPES[f.suffix], "no-cache" if f.suffix == ".html" else "max-age=86400")

    def do_POST(self):
        if urllib.parse.urlsplit(self.path).path != "/api/track":
            return self.send(404, {"status": "off"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(min(n, 4096)) or b"{}")
            word, pid = str(body.get("word", "")), str(body.get("id", ""))
        except (ValueError, AttributeError):
            return self.send(400, {"status": "bad"})
        code, out = track(word, pid)
        self.send(code, out)

    def log_message(self, fmt, *args):
        if "/api/" in self.path:
            super().log_message(fmt, *args)


if __name__ == "__main__":
    port = int(ENV.get("PORT") or 8000)
    print(f"http://127.0.0.1:{port}  (Unsplash key {'loaded' if KEY else 'MISSING: put it in .env'})")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
