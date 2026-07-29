"""
Shared LLM client (Google Gemini).

All nodes call chat() / chat_json() from here — never instantiate a client
inline. Keeping one entry point means the provider is swappable in exactly one
place: the six agent nodes have no idea which model is behind this module.
"""
import json
import logging
import time
from typing import Any

from django.conf import settings
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

logger = logging.getLogger(__name__)

_client: genai.Client | None = None

# Generous ceiling. Gemini "flash-latest" is a thinking model: internal reasoning
# consumes output budget, and a low cap silently truncates the reply mid-JSON.
MAX_OUTPUT_TOKENS = 8192

# Transient conditions worth retrying: rate limits and upstream capacity blips.
# Anything else (bad key, bad model, malformed request) fails immediately.
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 4
INITIAL_BACKOFF_SECONDS = 2.0


def get_client() -> genai.Client:
    """Lazily create a single shared Gemini client."""
    global _client
    if _client is None:
        if not settings.GEMINI_API_KEY:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Add it to backend/.env before running the pipeline."
            )
        _client = genai.Client(api_key=settings.GEMINI_API_KEY)
    return _client


# Not every model accepts a thinking budget (Gemma rejects it with a 400). We
# discover support once, at runtime, and remember the answer.
_supports_thinking = True


def _build_config(system: str, temperature: float, *, json_mode: bool):
    kwargs: dict[str, Any] = {
        "system_instruction": system,
        "temperature": temperature,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
    }
    if _supports_thinking:
        # Spend the budget on the answer, not on hidden reasoning.
        kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
    if json_mode:
        kwargs["response_mime_type"] = "application/json"
    return types.GenerateContentConfig(**kwargs)


def _status_code(exc: Exception) -> int | None:
    for attribute in ("code", "status_code"):
        value = getattr(exc, attribute, None)
        if isinstance(value, int):
            return value
    return None


def _generate(system: str, user: str, temperature: float, *, json_mode: bool):
    """Call the model, retrying transient failures with exponential backoff."""
    config = _build_config(system, temperature, json_mode=json_mode)
    backoff = INITIAL_BACKOFF_SECONDS

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return get_client().models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=user,
                config=config,
            )
        except (genai_errors.ServerError, genai_errors.ClientError) as exc:
            status = _status_code(exc)

            # thinking_config is the only advanced arg we send that a model may
            # reject. On ANY 400 while it's enabled, drop it and retry once — the
            # rejection message is often generic ("invalid argument"), so we can't
            # rely on it naming "thinking". Self-heals across model changes.
            global _supports_thinking
            if status == 400 and _supports_thinking:
                logger.warning("Model %s rejected the request; retrying without thinking_config.", settings.GEMINI_MODEL)
                _supports_thinking = False
                config = _build_config(system, temperature, json_mode=json_mode)
                continue

            if status not in RETRYABLE_STATUS or attempt == MAX_ATTEMPTS:
                raise
            logger.warning(
                "Gemini returned %s (attempt %s/%s); retrying in %.0fs",
                status,
                attempt,
                MAX_ATTEMPTS,
                backoff,
            )
            time.sleep(backoff)
            backoff *= 2

    raise RuntimeError("unreachable: retry loop exhausted without returning or raising")


def _was_truncated(response) -> bool:
    """True if the model stopped because it ran out of output budget."""
    for candidate in getattr(response, "candidates", None) or []:
        if str(getattr(candidate, "finish_reason", "")).endswith("MAX_TOKENS"):
            return True
    return False


def chat(system: str, user: str, *, temperature: float = 0.0) -> str:
    """Send a system+user prompt to the model and return the raw text reply."""
    return _generate(system, user, temperature, json_mode=False).text or ""


def embed(texts: list[str], *, is_query: bool = False) -> list[list[float]]:
    """
    Embed one or more texts for vector search.

    Retrieval quality depends on telling the model whether a text is a stored
    document or a search query, so the two use different task types.
    """
    if not texts:
        return []

    task_type = "RETRIEVAL_QUERY" if is_query else "RETRIEVAL_DOCUMENT"
    backoff = INITIAL_BACKOFF_SECONDS

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = get_client().models.embed_content(
                model=settings.GEMINI_EMBEDDING_MODEL,
                contents=texts,
                config=types.EmbedContentConfig(task_type=task_type),
            )
            return [list(item.values) for item in response.embeddings]
        except (genai_errors.ServerError, genai_errors.ClientError) as exc:
            status = _status_code(exc)
            if status not in RETRYABLE_STATUS or attempt == MAX_ATTEMPTS:
                raise
            logger.warning("Embedding call returned %s; retrying in %.0fs", status, backoff)
            time.sleep(backoff)
            backoff *= 2

    raise RuntimeError("unreachable: embed retry loop exhausted")


def _strip_fences(raw: str) -> str:
    """Models occasionally wrap JSON in ```json fences despite JSON mode."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]           # drop the opening fence line
        text = text.rsplit("```", 1)[0]          # drop the closing fence
    return text.strip()


def chat_json(system: str, user: str, *, temperature: float = 0.0) -> dict[str, Any]:
    """
    Same as chat(), but forces a JSON object reply and parses it.

    Agent nodes store their output in Postgres, so structured JSON is what we
    want almost everywhere. Retries once, since a malformed reply is usually a
    transient formatting slip rather than a persistent failure.
    """
    last_raw = ""
    for attempt in (1, 2):
        response = _generate(system, user, temperature, json_mode=True)
        last_raw = _strip_fences(response.text or "")

        if _was_truncated(response):
            # Retrying identically won't help; surface the real cause.
            raise ValueError(
                "Model reply was cut off (hit max_output_tokens). "
                f"Raise MAX_OUTPUT_TOKENS or shorten the prompt. Got: {last_raw[:300]}"
            )

        try:
            parsed = json.loads(last_raw)
        except json.JSONDecodeError:
            if attempt == 2:
                break
            continue

        if isinstance(parsed, dict):
            return parsed
        if attempt == 2:
            raise ValueError(f"Expected a JSON object, got {type(parsed).__name__}: {last_raw[:300]}")

    raise ValueError(f"Model did not return valid JSON after 2 attempts: {last_raw[:500]}")
