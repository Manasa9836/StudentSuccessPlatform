"""Run:  python check_gemini.py     (shows why Gemini is rejecting your key)"""
import os
import config

key = config.GEMINI_API_KEY
print("Key found      :", "YES" if key else "NO (check the GEMINI_API_KEY line in .env)")
if key:
    print("Key length     :", len(key), "(Google AI Studio keys are about 39 characters)")
    print("Starts with    :", key[:4] + "...", "(should be AIza)")
    print("Has spaces/quotes:", any(c in key for c in " \"'"))
print("Other key vars :", [n for n in ("GOOGLE_API_KEY", "GEMINI_API_KEY") if os.getenv(n)])
print("Model          :", config.GEMINI_MODEL)
if key:
    try:
        from google import genai
        client = genai.Client(api_key=key)   # keep it alive during the request
        reply = client.models.generate_content(
            model=config.GEMINI_MODEL, contents="Reply with the single word: ready")
        print("RESULT: SUCCESS ->", reply.text.strip())
    except Exception as error:
        print("RESULT: FAILED ->", error)
