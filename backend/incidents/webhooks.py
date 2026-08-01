"""
Webhook ingestion: signature verification + provider payload normalization.

Two concerns kept separate from the views:
  - Security: verify an HMAC-SHA256 signature over the raw request body, so only
    a caller holding the shared secret can create incidents.
  - Adaptation: turn each provider's payload shape into the {raw_error, service}
    the pipeline expects. Adding a provider is a new normalizer, nothing else.
"""
import hashlib
import hmac


def valid_signature(secret: str, body: bytes, provided: str | None, *, prefix: str = "") -> bool:
    """Constant-time check that `provided` is an HMAC-SHA256 of `body` under `secret`."""
    if not secret or not provided:
        return False
    if prefix and provided.startswith(prefix):
        provided = provided[len(prefix):]
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, provided)


def normalize_generic(payload: dict) -> dict:
    """A minimal provider-agnostic shape: {raw_error, service}."""
    return {
        "raw_error": (payload.get("raw_error") or "").strip(),
        "service": (payload.get("service") or "").strip(),
    }


def _sentry_service(event: dict) -> str:
    """Best-effort service name from Sentry tags / metadata."""
    tags = event.get("tags")
    wanted = ("server_name", "service", "app", "project", "environment")
    if isinstance(tags, dict):
        for key in wanted:
            if tags.get(key):
                return str(tags[key])
    elif isinstance(tags, list):
        # Sentry often sends tags as [[key, value], ...].
        as_dict = {k: v for pair in tags if isinstance(pair, (list, tuple)) and len(pair) == 2 for k, v in [pair]}
        for key in wanted:
            if as_dict.get(key):
                return str(as_dict[key])
    return str(event.get("project") or "")


def normalize_sentry(payload: dict) -> dict:
    """
    Reconstruct a Python-style traceback from a Sentry issue/event payload.

    Sentry's shape varies by integration; this reads the common
    data.event.exception.values[].stacktrace.frames path and degrades to the
    event title when frames aren't present.
    """
    data = payload.get("data", payload)
    event = data.get("event", data)

    title = event.get("title") or event.get("message") or "Sentry event"
    values = (event.get("exception") or {}).get("values") or []

    lines: list[str] = []
    for value in values:
        frames = (value.get("stacktrace") or {}).get("frames") or []
        # Sentry lists frames oldest-first (deepest last), matching a Python traceback.
        for frame in frames:
            filename = frame.get("filename") or frame.get("abs_path") or "?"
            lineno = frame.get("lineno")
            func = frame.get("function") or "?"
            lines.append(f'  File "{filename}", line {lineno}, in {func}')
            context = frame.get("context_line")
            if context:
                lines.append(f"    {context.strip()}")
        lines.append(f'{value.get("type", "Error")}: {value.get("value", "")}')

    raw_error = title if not lines else "Traceback (most recent call last):\n" + "\n".join(lines)
    return {"raw_error": raw_error, "service": _sentry_service(event)}
