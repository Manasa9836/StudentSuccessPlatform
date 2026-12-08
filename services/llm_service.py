"""
AI access for ELEVORA: Google Gemini first, Groq as an automatic backup.

Every AI call goes through _generate(), which tries in this order:
  1. Gemini, main model (GEMINI_MODEL), with short retries
  2. Gemini, extra models listed in GEMINI_FALLBACK_MODELS (if any)
  3. Groq (GROQ_API_KEY), only if Gemini failed

Two doors into it:
1. generate_text / generate_json_from_file : direct calls (marksheets, certificates).
2. get_crewai_llm                           : the LLM object CrewAI agents use.

Nothing here runs when the app starts. Missing keys only matter when someone
presses an AI button, and then a friendly message is shown. Keys are read from
.env only - never write a key into the code.
"""

import json
import re
import time

import config


class AIError(Exception):
    """An AI problem with a message that is safe to show to the user."""


def is_configured():
    return config.ai_is_configured()


def require_key():
    if not config.ai_is_configured():
        raise AIError(
            "The AI features need an API key. Add GEMINI_API_KEY=... to your .env "
            "file (free key at https://aistudio.google.com/apikey). You can also add "
            "GROQ_API_KEY=... as an automatic backup. Then restart the app."
        )


# Which provider answered the most recent call (shown as a small note in the UI).
_last = {"provider": None, "model": None, "gemini_error": None}


def _remember(provider, model):
    _last.update(provider=provider, model=model)
    try:  # remember per browser session, so one student's note never shows for another
        import streamlit as st
        st.session_state["ai_last_provider"] = (provider, model)
    except Exception:  # noqa: BLE001 - not running inside Streamlit
        pass


def last_provider():
    return dict(_last)


def backup_note():
    """A one-line note if the last answer came from the Groq backup, else ''."""
    provider, model = _last["provider"], _last["model"]
    try:
        import streamlit as st
        provider, model = st.session_state.get("ai_last_provider", (None, None))
    except Exception:  # noqa: BLE001
        pass
    if provider == "groq":
        return ("Gemini was unavailable, so the last AI answer came from the Groq "
                f"backup ({model}).")
    return ""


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
    """Worth one quick retry: a server hiccup. A quota error (429) is NOT retried."""
    code = getattr(error, "code", None)
    text = str(error).lower()
    if code == 429 or "resource_exhausted" in text or "quota" in text:
        return False
    return code in (500, 502, 503, 504) or "unavailable" in text or "overloaded" in text


_genai_clients = {}
_gemini_down_until = 0.0   # time.time() until which Gemini is skipped (only if Groq exists)


def _client():
    """One long-lived Gemini client per key. A throw-away client is closed by
    Python's garbage collector in the middle of a request ('client has been closed')."""
    key = config.GEMINI_API_KEY
    if key not in _genai_clients:
        from google import genai
        from google.genai import types
        _genai_clients[key] = genai.Client(
            api_key=key,
            http_options=types.HttpOptions(timeout=config.GEMINI_TIMEOUT_SECONDS * 1000))
    return _genai_clients[key]


def _is_key_problem(error):
    code = getattr(error, "code", None)
    text = str(error).lower()
    return code in (401, 403) or "api key not valid" in text or "api_key_invalid" in text \
        or "permission_denied" in text


def _gemini_models():
    seen, models = set(), []
    for name in [config.GEMINI_MODEL] + list(config.GEMINI_FALLBACK_MODELS):
        if name and name not in seen:
            seen.add(name)
            models.append(name)
    return models


def _gemini_generate(contents, system, temperature, json_mode):
    """Try Gemini (main model, then fallback models). Raises the last error."""
    from google.genai import types

    settings = {"temperature": temperature}
    if system:
        settings["system_instruction"] = system
    if json_mode:
        settings["response_mime_type"] = "application/json"
    cfg = types.GenerateContentConfig(**settings)

    last_error = None
    for index, model in enumerate(_gemini_models()):
        delays = [0, 2] if index == 0 else [0]
        for delay in delays:
            if delay:
                time.sleep(delay)
            try:
                response = _client().models.generate_content(
                    model=model, contents=contents, config=cfg)
                text = getattr(response, "text", None)
                if not text:
                    raise AIError("Gemini returned an empty answer.")
                _remember("gemini", model)
                return text
            except Exception as error:  # noqa: BLE001
                last_error = error
                if "client has been closed" in str(error).lower():
                    _genai_clients.pop(config.GEMINI_API_KEY, None)  # rebuild and retry
                    continue
                if _is_key_problem(error):
                    raise  # every Gemini model will reject the same key
                if not _is_retryable(error):
                    break  # try the next model
    raise last_error if last_error else AIError("Gemini did not answer.")


def _groq_generate(prompt_text, system, temperature, json_mode, file=None):
    """Call Groq's chat API (OpenAI-compatible) with plain HTTPS."""
    import httpx

    if file is not None and not str(file[1]).startswith("image/"):
        raise AIError("The Groq backup can read images but not PDF files.")

    if file is not None:
        import base64
        data_url = f"data:{file[1]};base64,{base64.b64encode(file[0]).decode()}"
        user_content = [{"type": "text", "text": prompt_text},
                        {"type": "image_url", "image_url": {"url": data_url}}]
        model = config.GROQ_VISION_MODEL
    else:
        user_content = prompt_text
        model = config.GROQ_MODEL

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user_content})
    body = {"model": model, "messages": messages, "temperature": temperature}
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    last_error = None
    for delay in (0, 2):
        if delay:
            time.sleep(delay)
        try:
            response = httpx.post(
                f"{config.GROQ_BASE_URL}/chat/completions", json=body, timeout=config.GROQ_TIMEOUT_SECONDS,
                headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"})
            if response.status_code in (429, 500, 502, 503, 504) and not delay:
                last_error = AIError(f"Groq returned {response.status_code}.")
                continue
            if response.status_code != 200:
                detail = response.text[:200]
                raise AIError(f"Groq returned {response.status_code}: {detail}")
            text = response.json()["choices"][0]["message"]["content"]
            if not text:
                raise AIError("Groq returned an empty answer.")
            _remember("groq", model)
            return text
        except AIError:
            raise
        except Exception as error:  # noqa: BLE001
            last_error = error
    raise AIError(f"Groq did not answer: {str(last_error)[:200]}")


def _contents_to_text(contents):
    return "\n\n".join(c for c in contents if isinstance(c, str))


def _generate(contents, system=None, temperature=0.3, json_mode=False, file=None):
    """
    Gemini first, Groq backup. `file` is optional (bytes, mime_type) for image or
    PDF input; Groq can only take images.
    """
    require_key()
    global _gemini_down_until
    gemini_error = None

    skip_gemini = (config.groq_is_configured() and time.time() < _gemini_down_until)
    if config.gemini_is_configured() and not skip_gemini:
        try:
            return _gemini_generate(contents, system, temperature, json_mode)
        except Exception as error:  # noqa: BLE001
            gemini_error = error
            _last["gemini_error"] = str(error)[:200]
            if config.groq_is_configured():
                # Skip Gemini for a while so the next clicks go straight to Groq.
                _gemini_down_until = time.time() + config.GEMINI_COOLDOWN_SECONDS

    if config.groq_is_configured():
        try:
            return _groq_generate(_contents_to_text(contents), system, temperature,
                                  json_mode, file)
        except AIError as groq_error:
            if gemini_error is not None:
                raise AIError(
                    f"{friendly_ai_error(gemini_error)} The Groq backup also failed: "
                    f"{groq_error}") from groq_error
            raise

    if isinstance(gemini_error, AIError):
        raise gemini_error
    raise AIError(friendly_ai_error(gemini_error))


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


def generate_json(prompt, system=None):
    """Ask for a JSON answer to a text prompt (works with Gemini or the Groq backup)."""
    return extract_json(_generate([prompt], system=system, temperature=0.0, json_mode=True))


def generate_json_from_file(prompt, file_bytes, mime_type):
    from google.genai import types

    part = types.Part.from_bytes(data=file_bytes, mime_type=mime_type) \
        if config.gemini_is_configured() else None
    contents = [prompt, part] if part is not None else [prompt]
    text = _generate(contents, temperature=0.0, json_mode=True,
                     file=(file_bytes, mime_type))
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
