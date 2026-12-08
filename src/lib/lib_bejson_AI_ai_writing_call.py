"""
Library:        lib_bejson_AI_ai_writing_call.py
Family:         AI
Description:    The writing-job call layer. One function turns "write this" into a
                 reply from any provider in the AI family, through the common
                 dispatch (lib_bejson_AI_ai_dispatch.ai_dispatch_call), and gives
                 book-writing apps what they need around it: bounded retry with
                 backoff for transient failures only, a typed error with a stable
                 code, secrets scrubbed from every message, and a reply that is a
                 plain str carrying the provider and model that produced it (so a
                 caller can record provenance without a second lookup).

                 It does not know about books, plans or chapters; it never reads
                 keys itself (the providers do, from their own registries); and it
                 never raises for provider-side failures except as AIWritingError
                 after retries are spent. Unsupported generation knobs reported by
                 the dispatch layer are logged, not hidden.
Release_Version: 1.0.1
Version:        1.0.0
Date:           2026-11-10
Author:         Elton Boehnen · boehnenelton2024@gmail.com · boehnenelton2024.pages.dev · github.com/boehnenelton
Format_Creator: Elton Boehnen
RELATIONAL_ID:  e74c0822-830f-4c5d-85e9-62d05c4c2db0
"""

import logging
import re
import time
from typing import Callable, Iterable, Optional, Tuple

VERSION = "1.0.0"
DEFAULT_PROVIDER = "geminirest"
_FALLBACK_PROVIDERS = ("groq", "openrouter", "gemini", "geminirest", "genai", "grok", "huggingface", "openai",
                       "tokenrouter", "ollama", "ollamalocal", "litertlm")
_logger = logging.getLogger("ai_writing_call")

# error-text markers -> (code, retryable); first match wins
_ERROR_CLASSES: Tuple[Tuple[str, str, bool], ...] = (
    ("rate_limited", r"\b429\b|rate.?limit|quota|resource.?exhausted|too many requests", True),
    ("server", r"\b5\d\d\b|overloaded|unavailable|internal error|bad gateway|temporar", True),
    ("network", r"timed? ?out|timeout|connection|network|dns|reset by peer|ssl", True),
    ("no_keys", r"\bno\b[^.]{0,30}\bkeys?\b|no api key|key.+not (found|configured|set)|not configured", False),
    ("auth", r"\b40[13]\b|unauthori[sz]ed|forbidden|invalid api key|permission denied|api key", False),
    ("sdk_missing", r"no module named|sdk.+(missing|not installed)|not installed|import", False),
    ("model_rejected", r"\b404\b|model.+(not found|unavailable|rejected)|unknown model", False),
)
_SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), re.compile(r"\bsk-[0-9A-Za-z_\-]{16,}"),
    re.compile(r"\bgsk_[0-9A-Za-z]{16,}"), re.compile(r"\bhf_[0-9A-Za-z]{16,}"),
    re.compile(r"(?i)bearer\s+[0-9A-Za-z._\-]{16,}"), re.compile(r"(?i)(api[_-]?key|token)=[^&\s\"']{8,}"),
)


class AIWritingError(RuntimeError):
    """A writing call that could not produce text. `code` is stable: rate_limited, server, network, no_keys,
    auth, sdk_missing, model_rejected, empty_reply, provider_unknown, empty_prompt, provider_error."""

    def __init__(self, code: str, message: str, *, retryable: bool = False, provider: Optional[str] = None,
                 model_id: Optional[str] = None, attempts: int = 0):
        super().__init__(f"[{code}] {message}")
        self.code, self.retryable, self.provider, self.model_id, self.attempts = code, retryable, provider, model_id, attempts


class WritingText(str):
    """The reply text. A plain str, plus where it came from."""
    provider: Optional[str] = None
    model_id: Optional[str] = None
    attempts: int = 1
    thought: str = ""
    unsupported_params: tuple = ()

    @property
    def model(self) -> Optional[str]:  # same attribute name BookWriter's service reads
        return self.model_id


# Why: error text from providers can echo the request URL or headers; nothing secret may reach a log or a caller.
# Input: text and any exact secret values to remove. Output: text with key-shaped strings replaced by [redacted].
def ai_writing_call_scrub(text: object, secrets: Iterable[str] = ()) -> str:
    out = str(text)
    for value in secrets:
        if value and len(value) >= 6:
            out = out.replace(value, "[redacted]")
    for pattern in _SECRET_PATTERNS:
        out = pattern.sub("[redacted]", out)
    return out


# Why: only transient failures are worth retrying; a bad key or missing model never gets better by waiting.
# Output: (code, retryable) for an error string.
def ai_writing_call_classify_error(error_text: str) -> Tuple[str, bool]:
    lowered = (error_text or "").lower()
    for code, pattern, retryable in _ERROR_CLASSES:
        if re.search(pattern, lowered):
            return code, retryable
    return "provider_error", False


def ai_writing_call_providers() -> Tuple[str, ...]:
    try:
        import lib_bejson_AI_ai_dispatch as Dispatch
        return tuple(Dispatch.PROVIDERS)
    except Exception:  # dispatch not importable here: fall back to the documented list
        return _FALLBACK_PROVIDERS


def _default_dispatch() -> Callable:
    import lib_bejson_AI_ai_dispatch as Dispatch
    return Dispatch.ai_dispatch_call


# Why: the single entry point for a writing call. Retries transient failures with capped exponential backoff, then raises.
# Input: prompt and settings. temperature/max_tokens are passed only when given. dispatch_fn and sleep_fn exist for tests.
# Output: WritingText. Raises AIWritingError (never a raw provider exception, never a secret in the message).
def ai_writing_call_run(prompt: str, *, provider: str = DEFAULT_PROVIDER, model_id: Optional[str] = None,
                    system_instruction: Optional[str] = None, temperature: Optional[float] = None,
                    max_tokens: Optional[int] = None, retries: int = 2, base_delay: float = 1.5, max_delay: float = 15.0,
                    dispatch_fn: Optional[Callable] = None, sleep_fn: Callable[[float], None] = time.sleep,
                    scrub_values: Iterable[str] = ()) -> WritingText:
    if not (prompt or "").strip():
        raise AIWritingError("empty_prompt", "The prompt is empty.", provider=provider)
    if provider not in ai_writing_call_providers():
        raise AIWritingError("provider_unknown", f"Unknown provider '{provider}'. Known: {', '.join(ai_writing_call_providers())}.", provider=provider)
    config = {}
    if temperature is not None:
        config["temperature"] = temperature
    if max_tokens is not None:
        config["max_tokens"] = max_tokens
    secrets = tuple(scrub_values)
    call = dispatch_fn or _default_dispatch()
    attempts = max(1, int(retries) + 1)
    last_code, last_message, last_model = "provider_error", "no attempt was made", model_id
    for attempt in range(1, attempts + 1):
        try:
            response = call(provider, prompt, model_id=model_id, system_instruction=system_instruction, **config)
            success, content = bool(response.get("success")), (response.get("content") or "").strip()
            error_text = response.get("error") or ""
            last_model = response.get("model_id") or model_id
        except Exception as exc:  # the dispatch contract says it does not raise for provider failures; be safe anyway
            success, content, error_text, response = False, "", f"{type(exc).__name__}: {exc}", {}
        if success and content:
            reply = WritingText(content)
            reply.provider, reply.model_id, reply.attempts = response.get("provider") or provider, last_model, attempt
            reply.thought = response.get("thought") or ""
            reply.unsupported_params = tuple(response.get("unsupported_params") or ())
            if reply.unsupported_params:
                _logger.info("provider %s could not honour: %s", provider, ", ".join(reply.unsupported_params))
            return reply
        if success:
            last_code, last_message, retryable = "empty_reply", "The model returned an empty reply.", True
        else:
            last_message = ai_writing_call_scrub(error_text or "unknown provider failure", secrets)
            last_code, retryable = ai_writing_call_classify_error(last_message)
        if not retryable or attempt == attempts:
            break
        delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
        _logger.warning("writing call attempt %d/%d failed (%s); retrying in %.1fs", attempt, attempts, last_code, delay)
        sleep_fn(delay)
    raise AIWritingError(last_code, last_message, retryable=last_code in ("rate_limited", "server", "network", "empty_reply"),
                         provider=provider, model_id=last_model, attempts=attempt)


# Why: apps pass a one-argument callable around (prompt in, text out); this builds it from settings once.
# Output: callable(prompt) -> WritingText; extra keyword settings override per call (model_id, temperature, system_instruction).
def ai_writing_call_make_generate_fn(*, provider: str = DEFAULT_PROVIDER, model_id: Optional[str] = None,
                                system_instruction: Optional[str] = None, temperature: Optional[float] = None,
                                max_tokens: Optional[int] = None, retries: int = 2,
                                dispatch_fn: Optional[Callable] = None, scrub_values: Iterable[str] = ()) -> Callable[..., WritingText]:
    base = dict(provider=provider, model_id=model_id, system_instruction=system_instruction, temperature=temperature,
                max_tokens=max_tokens, retries=retries, dispatch_fn=dispatch_fn, scrub_values=tuple(scrub_values))

    def generate(prompt: str, **overrides) -> WritingText:
        return ai_writing_call_run(prompt, **{**base, **overrides})
    return generate
