"""Vercel function: GET /api/photos?word=agenda -> photo candidates for a word.

Set UNSPLASH_ACCESS_KEY (and UNSPLASH_APP_NAME) in the Vercel project's
Environment Variables. The key stays on the server.
"""
import json
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _unsplash as u  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        word = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("word", [""])[0]
        code, out, cache = u.photos_response(word)
        data = json.dumps(out, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", cache)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
