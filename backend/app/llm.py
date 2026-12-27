"""LLM abstraction. Provider chosen by LLM_PROVIDER. Everything has a fallback, so a
dead/missing model never crashes the app - callers get None and use rule-based logic."""
import json
import re

import httpx

from .config import settings

LANG_RULES = {
    "en": "Reply in simple English.",
    "hi": "Reply entirely in Hindi (Devanagari script). Keep technical terms in English.",
    "hinglish": "Reply in Hinglish: Hindi written in Roman letters mixed naturally with English technical terms.",
}
_last_error: list[str] = []


def lang_rule(lang: str) -> str:
    return LANG_RULES.get(lang, LANG_RULES["en"])


class LLMError(Exception):
    pass


class BaseLLM:
    name = "base"

    def chat(self, system: str, user: str, json_mode: bool = False, temperature: float = 0.3, max_tokens: int = 400) -> str:
        raise NotImplementedError


class OllamaLLM(BaseLLM):
    name = "ollama"

    def chat(self, system, user, json_mode=False, temperature=0.3, max_tokens=400):
        payload = {
            "model": settings.ollama_model, "stream": False,
            "keep_alive": "30m",  # keep the model in RAM so later calls are fast
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "options": {"temperature": temperature, "num_predict": max_tokens, "num_ctx": 4096},
        }
        if json_mode:
            payload["format"] = "json"
        try:
            r = httpx.post(f"{settings.ollama_url}/api/chat", json=payload, timeout=150)
            r.raise_for_status()
            return r.json()["message"]["content"]
        except Exception as e:
            raise LLMError(f"Ollama unreachable or model missing ({type(e).__name__}). "
                           f"Run: ollama pull {settings.ollama_model}")


class GroqLLM(BaseLLM):
    name = "groq"  # free tier, OpenAI-compatible endpoint, key from console.groq.com (no card)

    def chat(self, system, user, json_mode=False, temperature=0.3, max_tokens=400):
        body = {"model": settings.groq_model, "temperature": temperature, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            r = httpx.post("https://api.groq.com/openai/v1/chat/completions", json=body, timeout=60,
                           headers={"Authorization": f"Bearer {settings.groq_api_key}"})
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        except Exception as e:
            raise LLMError(f"Groq request failed ({type(e).__name__}); free tier may be rate-limited.")


class GraniteStub(BaseLLM):
    name = "granite"

    def chat(self, system, user, json_mode=False, temperature=0.3, max_tokens=400):
        raise LLMError("IBM watsonx Granite is a disabled stub in this build.")


def get_llm() -> BaseLLM:
    p = settings.llm_provider.lower()
    if p == "groq" and settings.groq_api_key:
        return GroqLLM()
    if p == "granite":
        return GraniteStub()
    return OllamaLLM()


def ask(system: str, user: str, json_mode: bool = False, temperature: float = 0.3, max_tokens: int = 400) -> str | None:
    """Returns text or None (never raises). Error text is kept for last_error()."""
    try:
        out = get_llm().chat(system, user, json_mode, temperature, max_tokens).strip()
        if not out:
            _last_error.append("The AI model returned an empty answer.")
            return None
        return out
    except LLMError as e:
        _last_error.append(str(e))
        return None


def _extract_json(text: str | None):
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def ask_json(system: str, user: str, max_tokens: int = 400) -> dict | None:
    data = _extract_json(ask(system, user, json_mode=True, max_tokens=max_tokens))
    if data is None and not _last_error:
        _last_error.append("The AI model did not return valid JSON.")
    return data if isinstance(data, dict) else None


def last_error() -> str | None:
    """Return (and clear) the most recent LLM problem, for user-friendly warnings."""
    if not _last_error:
        return None
    msg = _last_error[-1]
    _last_error.clear()
    return msg + " Used rule-based fallback instead."


def status() -> dict:
    try:
        if get_llm().name == "ollama":
            r = httpx.get(f"{settings.ollama_url}/api/tags", timeout=3)
            names = [m["name"] for m in r.json().get("models", [])]
            return {"provider": "ollama", "model": settings.ollama_model, "ok": True,
                    "model_pulled": any(settings.ollama_model in n for n in names)}
        return {"provider": get_llm().name, "ok": True}
    except Exception:
        return {"provider": settings.llm_provider, "model": settings.ollama_model, "ok": False}
