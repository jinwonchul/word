"""Local server for the vocabulary site.

    python server.py            # then open http://127.0.0.1:8000

The Unsplash logic is in api/_unsplash.py, shared with the Vercel functions
api/photos.py and api/track.py. The Access Key is read from .env and is never
sent to the browser.

  GET  /api/config               -> Supabase URL + publishable key for the page (from .env)
  GET  /api/photos?word=agenda   -> photo candidates for a word (from data/unsplash.json)
  POST /api/track  {word, id}    -> tells Unsplash a photo was chosen (download_location)

Only index.html and audio/*.mp3 are served as files, so .env and the scripts
can never be downloaded from this server.
"""
import json
import re
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "api"))
import _config  # noqa: E402
import _unsplash as u  # noqa: E402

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
        if url.path == "/api/config":
            code, out = _config.public_config()
            return self.send(code, out)
        if url.path == "/api/photos":
            word = urllib.parse.parse_qs(url.query).get("word", [""])[0]
            code, out, cache = u.photos_response(word)
            return self.send(code, out, cache=cache)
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
        n = int(self.headers.get("Content-Length") or 0)
        code, out = u.track_request(self.rfile.read(min(n, 4096)))
        self.send(code, out)

    def log_message(self, fmt, *args):
        if "/api/" in self.path:
            super().log_message(fmt, *args)


if __name__ == "__main__":
    port = int(u.ENV.get("PORT") or 8000)
    print(f"http://127.0.0.1:{port}  (Unsplash key {'loaded' if u.KEY else 'MISSING: put it in .env'})")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
