"""Run:  python check_ai.py    (times Gemini and Groq separately, so you can see which is slow)"""
import time

import config

print("Gemini key :", "YES" if config.GEMINI_API_KEY else "NO", "| model:", config.GEMINI_MODEL)
print("Groq key   :", "YES" if config.GROQ_API_KEY else "NO", "| model:", config.GROQ_MODEL)
print("Timeouts   : Gemini", config.GEMINI_TIMEOUT_SECONDS, "s, Groq", config.GROQ_TIMEOUT_SECONDS, "s\n")

from services import llm_service as l  # noqa: E402

if config.GEMINI_API_KEY:
    start = time.time()
    try:
        text = l._gemini_generate(["Reply with one word: ready"], None, 0.0, False)
        print(f"Gemini OK   in {time.time() - start:.1f}s ->", text.strip()[:40])
    except Exception as error:  # noqa: BLE001
        print(f"Gemini FAIL after {time.time() - start:.1f}s ->", str(error)[:200])
if config.GROQ_API_KEY:
    start = time.time()
    try:
        text = l._groq_generate("Reply with one word: ready", None, 0.0, False)
        print(f"Groq   OK   in {time.time() - start:.1f}s ->", text.strip()[:40])
    except Exception as error:  # noqa: BLE001
        print(f"Groq   FAIL after {time.time() - start:.1f}s ->", str(error)[:200])
