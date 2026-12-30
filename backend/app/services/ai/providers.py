"""One interface over Gemini, Groq, OpenRouter and Ollama.

Providers are tried in AI_PROVIDER_ORDER. One without configuration is skipped, and one that fails hands over
to the next. When none can answer, AiUnavailable is raised and the caller says so plainly: no text is made up.
"""
import base64
import json
import logging
import re
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field

import httpx

from ...config import get_settings
from ...errors import ApiError

log = logging.getLogger("fitnova.ai")


class AiUnavailable(ApiError):
    def __init__(self, message="No AI model is connected right now.", code="ai_unavailable"):
        super().__init__(503, code, message)


class ProviderError(Exception):
    pass


@dataclass
class Media:
    mime: str
    data: bytes | None = None  # sent inline
    uri: str | None = None  # a public YouTube link (Gemini only)


@dataclass
class Request:
    system: str
    messages: list[dict]  # [{"role": "user" | "assistant", "content": str}]
    json_mode: bool = False
    max_tokens: int = 900
    temperature: float = 0.4
    media: list[Media] = field(default_factory=list)

    @property
    def needs(self) -> str:
        if any(m.uri or m.mime.startswith("video/") for m in self.media):
            return "video"
        return "vision" if self.media else "text"


class Provider:
    name = ""

    def model(self, needs: str) -> str | None:
        """The model to use for text, vision or video, or None when this provider cannot do it."""
        raise NotImplementedError

    def stream(self, req: Request) -> Iterator[str]:
        raise NotImplementedError

    @staticmethod
    def _lines(url: str, headers: dict, body: dict) -> Iterator[str]:
        timeout = httpx.Timeout(get_settings().ai_timeout_seconds, connect=8)
        try:
            with httpx.stream("POST", url, headers=headers, json=body, timeout=timeout) as res:
                if res.status_code != 200:
                    res.read()
                    raise ProviderError(f"HTTP {res.status_code}")
                yield from res.iter_lines()
        except httpx.HTTPError as exc:
            raise ProviderError(type(exc).__name__) from exc


class Gemini(Provider):
    name = "gemini"

    def model(self, needs):
        s = get_settings()
        return s.gemini_model if s.gemini_api_key else None

    def stream(self, req):
        s = get_settings()
        contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                    for m in req.messages]
        for m in req.media:
            part = ({"file_data": {"file_uri": m.uri}} if m.uri
                    else {"inline_data": {"mime_type": m.mime, "data": base64.b64encode(m.data).decode()}})
            contents[-1]["parts"].insert(0, part)
        config = {"temperature": req.temperature, "maxOutputTokens": req.max_tokens * 4}  # leaves room for thinking tokens
        if req.json_mode:
            config["responseMimeType"] = "application/json"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{s.gemini_model}:streamGenerateContent?alt=sse"
        body = {"system_instruction": {"parts": [{"text": req.system}]}, "contents": contents, "generationConfig": config}
        for line in self._lines(url, {"x-goog-api-key": s.gemini_api_key}, body):
            if line.startswith("data:"):
                for cand in json.loads(line[5:]).get("candidates", []):
                    for part in cand.get("content", {}).get("parts", []):
                        if part.get("text") and not part.get("thought"):
                            yield part["text"]


class OpenAICompatible(Provider):
    url = ""

    def key(self) -> str:
        raise NotImplementedError

    def stream(self, req):
        messages = [{"role": "system", "content": req.system}, *req.messages]
        if req.media:
            images = [{"type": "image_url", "image_url": {"url": f"data:{m.mime};base64,{base64.b64encode(m.data).decode()}"}}
                      for m in req.media]
            messages[-1] = {"role": "user", "content": [{"type": "text", "text": messages[-1]["content"]}, *images]}
        body = {"model": self.model(req.needs), "messages": messages, "stream": True, "temperature": req.temperature,
                "max_tokens": req.max_tokens * 2}
        if req.json_mode:
            body["response_format"] = {"type": "json_object"}
        for line in self._lines(self.url, {"Authorization": f"Bearer {self.key()}"}, body):
            if line.startswith("data:") and line[5:].strip() != "[DONE]":
                choices = json.loads(line[5:]).get("choices") or [{}]
                if text := choices[0].get("delta", {}).get("content"):
                    yield text


class Groq(OpenAICompatible):
    name, url = "groq", "https://api.groq.com/openai/v1/chat/completions"

    def key(self):
        return get_settings().groq_api_key

    def model(self, needs):
        return get_settings().groq_model if self.key() and needs == "text" else None


class OpenRouter(OpenAICompatible):
    name, url = "openrouter", "https://openrouter.ai/api/v1/chat/completions"

    def key(self):
        return get_settings().openrouter_api_key

    def model(self, needs):
        s = get_settings()
        if not self.key() or needs == "video":
            return None
        return (s.openrouter_vision_model or None) if needs == "vision" else s.openrouter_model


class Ollama(Provider):
    name = "ollama"
    _seen: tuple[float, dict] = (0.0, {})
    _busy = threading.Lock()

    def installed(self) -> dict[str, list[str]]:
        """Installed models and what each can do. Cached briefly so status checks stay quick."""
        at, models = Ollama._seen
        if at and time.monotonic() - at < 60:
            return models
        if at and self._busy.acquire(blocking=False):  # known before: answer now, look again in the background
            threading.Thread(target=self._refresh, daemon=True).start()
        return models if at else self._look()

    def _refresh(self):
        try:
            self._look()
        finally:
            self._busy.release()

    def _look(self) -> dict[str, list[str]]:
        base = get_settings().ollama_base_url.rstrip("/")
        models = {}
        try:
            with httpx.Client(timeout=2.5) as client:
                for m in client.get(f"{base}/api/tags").json().get("models", []):
                    show = client.post(f"{base}/api/show", json={"model": m["name"]}).json()
                    models[m["name"]] = show.get("capabilities", ["completion"])
        except (httpx.HTTPError, ValueError, KeyError):
            models = {}
        Ollama._seen = (time.monotonic(), models)
        return models

    def model(self, needs):
        s = get_settings()
        if not s.ollama_base_url or needs == "video":
            return None
        models = self.installed()
        wanted, capability = (s.ollama_vision_model, "vision") if needs == "vision" else (s.ollama_model, "completion")
        if wanted:
            return next((m for m in models if m == wanted or m.split(":")[0] == wanted), None)
        return next((m for m, caps in models.items() if capability in caps), None)

    def stream(self, req):
        messages = [{"role": "system", "content": req.system}, *[dict(m) for m in req.messages]]
        if req.media:
            messages[-1]["images"] = [base64.b64encode(m.data).decode() for m in req.media]
        body = {"model": self.model(req.needs), "messages": messages, "stream": True, "keep_alive": "20m",
                "options": {"temperature": req.temperature, "num_predict": req.max_tokens, "num_ctx": 6144}}
        if req.json_mode:
            body["format"] = "json"
        for line in self._lines(f"{get_settings().ollama_base_url.rstrip('/')}/api/chat", {}, body):
            if line:
                data = json.loads(line)
                if data.get("error"):
                    raise ProviderError("model error")
                if text := data.get("message", {}).get("content"):
                    yield text


REGISTRY: dict[str, Provider] = {p.name: p for p in (Gemini(), Groq(), OpenRouter(), Ollama())}


def available(needs: str = "text") -> list[tuple[Provider, str]]:
    out = []
    for name in get_settings().ai_provider_order.split(","):
        provider = REGISTRY.get(name.strip())
        if provider and (model := provider.model(needs)):
            out.append((provider, model))
    return out


def status() -> dict:
    return {needs: (f"{found[0][0].name}/{found[0][1]}" if (found := available(needs)) else None)
            for needs in ("text", "vision", "video")}


def stream(req: Request) -> Iterator[tuple[str, str]]:
    """Yield (provider label, text). Falls over to the next provider only if nothing has been sent yet."""
    for provider, model in available(req.needs):
        sent, label = False, f"{provider.name}/{model}"
        try:
            for text in provider.stream(req):
                sent = True
                yield label, text
            if sent:
                return
            log.warning("ai provider %s returned nothing", provider.name)
        except (ProviderError, ValueError, KeyError) as exc:
            log.warning("ai provider %s failed: %s", provider.name, exc)
            if sent:
                raise AiUnavailable("The AI model stopped part-way through. Please try again.", "ai_interrupted") from exc
    raise AiUnavailable()


def complete(req: Request) -> tuple[str, str]:
    label, parts = "", []
    for label, text in stream(req):
        parts.append(text)
    return "".join(parts).strip(), label


def complete_json(req: Request) -> tuple[dict, str]:
    req.json_mode = True
    text, label = complete(req)
    match = re.search(r"\{.*\}", text, flags=re.S)
    try:
        value = json.loads(match.group(0) if match else text)
    except ValueError as exc:
        raise AiUnavailable("The AI model gave an answer FitNova could not read. Please try again.", "ai_unreadable") from exc
    if not isinstance(value, dict):
        raise AiUnavailable("The AI model gave an answer FitNova could not read. Please try again.", "ai_unreadable")
    return value, label
