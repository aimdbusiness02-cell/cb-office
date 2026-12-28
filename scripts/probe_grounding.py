"""Does Gemini 'Grounding with Google Search' work on OUR free key? One tiny call per model, nothing is stored.

  python scripts/probe_grounding.py

Prints only: the model, HTTP status, whether search was used, the number of sources, and the first error words.
It never prints your key. A 429 or 400 that mentions grounding/billing means the free tier does not include it.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemma-4-31b-it"]
ASK = "Which NBA games are scheduled for tomorrow? Use web search. Answer in two short lines."


def load_env() -> None:
    p = Path(__file__).resolve().parents[1] / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main() -> None:
    load_env()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        print("GEMINI_API_KEY not found in .env")
        return
    for model in MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        body = {"contents": [{"parts": [{"text": ASK}]}], "tools": [{"google_search": {}}]}
        req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
                cand = (data.get("candidates") or [{}])[0]
                gm = cand.get("groundingMetadata") or {}
                print(f"{model}: HTTP 200 | search used: {bool(gm.get('webSearchQueries'))} | sources: {len(gm.get('groundingChunks') or [])}")
        except urllib.error.HTTPError as e:
            msg = ""
            try:
                msg = json.loads(e.read()).get("error", {}).get("message", "")[:160]
            except Exception:  # noqa: BLE001
                pass
            print(f"{model}: HTTP {e.code} | {msg}")
        except Exception as e:  # noqa: BLE001
            print(f"{model}: failed ({type(e).__name__})")


if __name__ == "__main__":
    main()