"""Vercel function: POST /api/track {word, id} -> tells Unsplash the user chose this photo.

Calls the photo's download_location with the Access Key, as the Unsplash API
guidelines require when a photo is used. Only download_location URLs from the
stored search results are ever requested.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _unsplash as u  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        code, out = u.track_request(self.rfile.read(min(n, 4096)))
        data = json.dumps(out, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
