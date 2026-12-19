"""Vercel function: GET /api/config -> Supabase Project URL and publishable key for the page.

Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in the Vercel project's
Environment Variables. Never put a secret / service_role key there.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _config  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        code, out = _config.public_config()
        data = json.dumps(out).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
