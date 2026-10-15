from __future__ import annotations

import logging

import pytest

from music_taste.utils.logging import RedactSecretsFilter, configure_logging, redact


@pytest.mark.parametrize(
    "text",
    [
        "Authorization: Bearer BQD.abc-123_xyz",
        "GET http://127.0.0.1:8501/?code=AQBabc123&state=s",
        "form refresh_token=AQ-secret_value",
        '{"access_token": "BQD-secret"}',
        "code_verifier=abcDEF123-_~",
    ],
)
def test_secrets_are_redacted(text: str) -> None:
    out = redact(text)

    assert "[REDACTED]" in out
    for secret in ("BQD", "AQB", "AQ-secret", "abcDEF"):
        assert secret not in out


def test_filter_rewrites_formatted_message() -> None:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "token %s", ("Bearer abc",), None)

    RedactSecretsFilter().filter(record)

    assert record.getMessage() == "token Bearer [REDACTED]"


def test_configure_logging_is_idempotent_and_quiets_httpx() -> None:
    configure_logging("INFO")
    configure_logging("INFO")

    root = logging.getLogger()
    for handler in root.handlers:
        assert sum(isinstance(f, RedactSecretsFilter) for f in handler.filters) == 1
    assert logging.getLogger("httpx").level == logging.WARNING
