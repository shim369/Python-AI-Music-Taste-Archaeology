"""Logging setup that keeps OAuth secrets out of log output (design R15)."""

from __future__ import annotations

import logging
import re

_REDACTED = "[REDACTED]"
_SECRET_PATTERNS = (
    re.compile(r"(?i)(bearer\s+)[\w.~+/=-]+"),
    re.compile(
        r"(?i)(\b(?:access_token|refresh_token|code_verifier|code|client_secret)"
        r"[\"']?\s*[=:]\s*[\"']?)[\w.~+/=-]+"
    ),
)
# httpx logs every request URL at INFO; keep it quiet.
_NOISY_LOGGERS = ("httpx", "httpcore")


def redact(text: str) -> str:
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(lambda m: m.group(1) + _REDACTED, text)
    return text


class RedactSecretsFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = redact(message)
        if redacted != message:
            record.msg = redacted
            record.args = None
        return True


def configure_logging(level: str) -> None:
    """Idempotent: safe to call again, for example once per app created in tests."""
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(level=level.upper())
    for handler in root.handlers:
        if not any(isinstance(f, RedactSecretsFilter) for f in handler.filters):
            handler.addFilter(RedactSecretsFilter())
    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
