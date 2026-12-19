"""Browser-safe settings for the page, read from the environment (Vercel) or .env (local).

A plain HTML page can't read .env, so the page asks GET /api/config, which
server.py and the Vercel function api/config.py answer from here.

Only the Supabase Project URL and the *publishable* key are ever returned.
A secret / service_role key is refused, so it can never reach a browser.
"""
import base64
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _env():
    env = {}
    for name in (".env", ".env.local"):  # .env.local wins
        p = ROOT / name
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
    env.update({k: v for k, v in os.environ.items() if k.startswith("SUPABASE_")})
    return env


def _is_secret(key):
    if key.startswith("sb_secret_"):
        return True
    if key.count(".") == 2:  # legacy JWT key: only the anon role is browser-safe
        try:
            part = key.split(".")[1]
            claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
            return claims.get("role") != "anon"
        except ValueError:
            return True
    return False


def public_config():
    """(HTTP status, JSON body) for GET /api/config."""
    env = _env()
    url = env.get("SUPABASE_URL", "").rstrip("/")
    key = env.get("SUPABASE_PUBLISHABLE_KEY", "")
    if not url or not key:
        return 503, {"error": "missing", "detail": "SUPABASE_URL or SUPABASE_PUBLISHABLE_KEY is not set"}
    if _is_secret(key):
        return 500, {"error": "secret_key", "detail": "SUPABASE_PUBLISHABLE_KEY holds a secret key; use the publishable key"}
    if not url.startswith("https://"):
        return 500, {"error": "bad_url", "detail": "SUPABASE_URL must start with https://"}
    return 200, {"supabaseUrl": url, "supabaseKey": key}
