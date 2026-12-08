
import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import errors

load_dotenv(r"E:\ELEVORA\.env", override=True)

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY", "").strip()
)

models = [
    "gemini-3.8-flash",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite"
]

for model in models:
    print(f"\nTesting {model}...")

    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model=model,
                contents="Hello ELEVORA! Reply in one sentence."
            )
            print("SUCCESS!")
            print(response.text)
            raise SystemExit

        except errors.ServerError as e:
            print(f"Temporary server error: {e}")
            time.sleep(5)

        except errors.APIError as e:
            print(f"API error: {e}")
            break

print("\nNo model succeeded. Try again later.")
