from __future__ import annotations

import pytest

from music_taste.security import hash_password, verify_password


def test_round_trip() -> None:
    encoded = hash_password("correct horse battery")

    assert encoded.startswith("scrypt$")
    assert "correct horse" not in encoded
    assert verify_password("correct horse battery", encoded) is True
    assert verify_password("correct horse batterY", encoded) is False


def test_each_hash_uses_a_new_salt() -> None:
    assert hash_password("same password") != hash_password("same password")


@pytest.mark.parametrize(
    "encoded", ["", "plain", "bcrypt$1$2$3$a$b", "scrypt$x$8$1$a$b", "scrypt$16384$8$1$!!$b"]
)
def test_malformed_hash_never_verifies(encoded: str) -> None:
    assert verify_password("anything", encoded) is False


def test_empty_password_is_refused() -> None:
    with pytest.raises(ValueError, match="empty"):
        hash_password("")
