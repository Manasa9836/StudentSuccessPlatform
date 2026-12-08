"""
Google Gemini access - the ONLY AI provider used by ELEVORA.

Two doors into Gemini:
1. generate_text / generate_json_from_file : direct calls (marksheet reading).
2. get_crewai_llm                           : the LLM object CrewAI agents use.

Nothing here runs when the app starts. A missing GEMINI_API_KEY only matters
when someone presses an AI button, and then a friendly message is shown.
"""

import json
import re
import time

import config


class AIError(Exception):
    """An AI problem with a message that is safe to show to the user."""


def is_configured():
    return config.gemini_is_configured()


def require_key():
    if not config.gemini_is_configured():
        raise AIError(
            "The AI features need a Gemini API key. Add GEMINI_API_KEY=... "
            "to your .env file (get a free key at https://aistudio.google.com/apikey) "
            "and restart the app."
        )


def friendly_ai_error(error):
    text = str(error)
    lower = text.lower()
    code = getattr(error, "code", None)
    if code == 429 or "429" in text or "quota" in lower or "rate limit" in lower \
            or "resource_exhausted" in lower:
        return ("Gemini is busy or your free quota is used up. "
                "Please wait a minute and try again.")
    if code in (401, 403) or "api key not valid" in lower or "permission_denied" in lower \
            or "api_key_invalid" in lower:
        return ("Gemini rejected the API key. Check GEMINI_API_KEY in your .env file "
                "and run: python check_gemini.py   (Google said: "
                f"{text[:160]})")
    if code in (500, 502, 503, 504) or "unavailable" in lower or "overloaded" in lower:
        return "Gemini is temporarily unavailable. Please try again shortly."
    if "timed out" in lower or "timeout" in lower or "connection" in lower:
        return "Could not reach Gemini. Check your internet connection."
    if "safety" in lower or "blocked" in lower:
        return "Gemini blocked this request for safety reasons. Try rephrasing."
    return f"The AI service returned an error: {text[:250]}"


def _is_retryable(error):
    code = getattr(error, "code", None)
    text = str(error).lower()
    return code in (429, 500, 502, 503, 504) or "unavailable" in text \
        or "overloaded" in text or "resource_exhausted" in text


_genai_clients = {}


def _client():
    """One long-lived Gemini client per key. A throw-away client is closed by
    Python's garbage collector in the middle of a request ('client has been closed')."""
    key = config.GEMINI_API_KEY
    if key not in _genai_clients:
        from google import genai
        _genai_clients[key] = genai.Client(api_key=key)
    return _genai_clients[key]


def _generate(contents, system=None, temperature=0.3, json_mode=False):
    require_key()
    from google.genai import types

    settings = {"temperature": temperature}
    if system:
        settings["system_instruction"] = system
    if json_mode:
        settings["response_mime_type"] = "application/json"
    cfg = types.GenerateContentConfig(**settings)

    delays = [0, 3, 8]
    last_error = None
    for delay in delays:
        if delay:
            time.sleep(delay)
        try:
            response = _client().models.generate_content(
                model=config.GEMINI_MODEL, contents=contents, config=cfg)
            text = getattr(response, "text", None)
            if not text:
                raise AIError("Gemini returned an empty answer. Please try again.")
            return text
        except AIError:
            raise
        except Exception as error:  # noqa: BLE001
            last_error = error
            if "client has been closed" in str(error).lower():
                _genai_clients.pop(config.GEMINI_API_KEY, None)  # rebuild and retry
                continue
            if not _is_retryable(error):
                break
    raise AIError(friendly_ai_error(last_error))


def generate_text(prompt, system=None, temperature=0.3):
    return _generate([prompt], system=system, temperature=temperature)


def extract_json(text):
    """Pull a JSON object/array out of an AI answer (handles ```json fences)."""
    if text is None:
        raise AIError("The AI returned no text.")
    cleaned = str(text).strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL | re.IGNORECASE)
    if fenced:
        cleaned = fenced.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = cleaned.find(opener), cleaned.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError:
                continue
    raise AIError("The AI answer was not in the expected format. Please try again.")


def generate_json_from_file(prompt, file_bytes, mime_type):
    from google.genai import types

    part = types.Part.from_bytes(data=file_bytes, mime_type=mime_type)
    text = _generate([prompt, part], temperature=0.0, json_mode=True)
    return extract_json(text)


# --------------------------------------------------
# CREWAI
# --------------------------------------------------

_crewai_llm = None


def _build_direct_llm():
    """
    A CrewAI language model that talks to Gemini through Google's own SDK (the
    same route check_gemini.py uses), so every Gemini key format that works
    there - including the newer 'AQ.' keys - also works inside CrewAI.
    """
    from crewai import BaseLLM

    class GeminiDirectLLM(BaseLLM):
        def call(self, messages, tools=None, callbacks=None,
                 available_functions=None, from_task=None, from_agent=None,
                 response_model=None):
            if isinstance(messages, str):
                system, text = None, messages
            else:
                system_parts, chat = [], []
                for message in messages:
                    content = message.get("content") or ""
                    if isinstance(content, list):
                        content = " ".join(str(part.get("text", part))
                                           if isinstance(part, dict) else str(part)
                                           for part in content)
                    if message.get("role") == "system":
                        system_parts.append(str(content))
                    else:
                        chat.append(f"{message.get('role', 'user').upper()}: {content}")
                system = "\n\n".join(system_parts) or None
                text = "\n\n".join(chat)
            return _generate([text], system=system, temperature=0.3)

        def supports_function_calling(self):
            return False

        def supports_stop_words(self):
            return False

        def get_context_window_size(self):
            return 1_000_000

    return GeminiDirectLLM(model=f"gemini/{config.GEMINI_MODEL}", temperature=0.3)


def get_crewai_llm():
    """The Gemini model that CrewAI agents use (created on first use)."""
    global _crewai_llm
    require_key()
    if _crewai_llm is None:
        _crewai_llm = _build_direct_llm()
    return _crewai_llm


def run_single_agent_crew(role, goal, backstory, task_description, expected_output):
    """
    Run one CrewAI agent on one task and return the text answer.
    All ELEVORA crews are built on top of this so error handling is in one place.
    """
    require_key()
    try:
        from crewai import Agent, Crew, Process, Task

        agent = Agent(
            role=role, goal=goal, backstory=backstory,
            llm=get_crewai_llm(), verbose=False, allow_delegation=False,
        )
        task = Task(description=task_description,
                    expected_output=expected_output, agent=agent)
        crew = Crew(agents=[agent], tasks=[task],
                    process=Process.sequential, verbose=False)
        output = crew.kickoff()
    except AIError:
        raise
    except Exception as error:  # noqa: BLE001
        raise AIError(friendly_ai_error(error)) from error

    text = getattr(output, "raw", None) or str(output)
    if not text or not str(text).strip():
        raise AIError("The AI returned an empty answer. Please try again.")
    return str(text).strip()
