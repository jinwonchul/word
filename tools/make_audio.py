"""Generate pronunciation MP3s for every word and example in index.html with edge-tts.

    python -m pip install edge-tts
    python tools/make_audio.py            # only files that are missing
    python tools/make_audio.py --force    # regenerate everything

Files go to audio/<slug>.mp3 (the word) and audio/<slug>_ex.mp3 (the example).
"""
import argparse
import asyncio
import json
import re
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "audio"
VOICE = "en-US-AriaNeural"


def slug(word: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", word.lower()).strip("-")


def load_words():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    block = html[html.index("const LOCAL_W=[") : html.index("].map(")]
    rows = [json.loads(line.rstrip(",")) for line in block.splitlines() if line.startswith('["')]
    if len(rows) != 50:
        raise SystemExit(f"expected 50 words, found {len(rows)}")
    return rows


async def say(text: str, path: Path, force: bool, sem: asyncio.Semaphore):
    if path.exists() and not force:
        return False
    async with sem:
        for attempt in range(3):
            try:
                await edge_tts.Communicate(text, VOICE).save(str(path))
                return True
            except Exception as e:  # network hiccups: retry
                if attempt == 2:
                    raise RuntimeError(f"{path.name}: {e}") from e
                await asyncio.sleep(2)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    sem = asyncio.Semaphore(4)
    jobs = []
    for w, _pos, _mean, ex, *_ in load_words():
        s = slug(w)
        jobs.append(say(w, OUT / f"{s}.mp3", args.force, sem))
        jobs.append(say(ex, OUT / f"{s}_ex.mp3", args.force, sem))
    made = sum(await asyncio.gather(*jobs))
    print(f"{made} files written, {len(jobs) - made} already there -> {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
